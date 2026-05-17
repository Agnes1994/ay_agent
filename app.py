"""Drug Intelligence Agent - Streamlit Main Page."""

from dotenv import load_dotenv
load_dotenv()

import streamlit as st

from services.i18n import t
from services.llm import get_provider_label

st.set_page_config(
    page_title="Drug Intelligence Agent",
    page_icon="\U0001f48a",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.2rem;
        font-weight: 700;
        background: linear-gradient(90deg, #1a73e8, #34a853);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 0.5rem;
    }
    .sub-header {
        color: #5f6368;
        font-size: 1.1rem;
        margin-bottom: 2rem;
    }
</style>
""", unsafe_allow_html=True)

# Global search query (shared across pages)
if "global_query" not in st.session_state:
    st.session_state.global_query = ""
if "ui_lang" not in st.session_state:
    st.session_state.ui_lang = "zh"
# 会话级 thread_id，用于 LangGraph checkpoint 的多轮上下文
if "thread_id" not in st.session_state:
    import uuid as _uuid
    st.session_state.thread_id = f"st-{_uuid.uuid4().hex[:12]}"

# Sidebar
with st.sidebar:
    st.markdown(f"## \U0001f48a {t('sidebar_title')}")
    st.caption(t("sidebar_caption"))
    st.divider()
    selected_lang = st.radio(
        t("lang_label"),
        options=[("zh", t("lang_zh")), ("en", t("lang_en"))],
        format_func=lambda x: x[1],
        index=0 if st.session_state.get("ui_lang") == "zh" else 1,
        horizontal=True,
    )
    st.session_state["ui_lang"] = selected_lang[0]
    st.text_input(
        t("global_query"),
        key="global_query",
        placeholder=t("global_query_placeholder"),
        help=t("global_query_help"),
    )
    QUERY_TYPE_OPTIONS = [
        (t("query_type_auto"), ""),
        (t("query_type_drug"), "drug"),
        (t("query_type_target"), "target"),
        (t("query_type_biomarker"), "biomarker"),
        (t("query_type_disease"), "disease"),
    ]
    query_type_label = st.selectbox(
        t("query_type"),
        [label for label, _ in QUERY_TYPE_OPTIONS],
        help=t("query_type_help"),
    )
    if st.button(t("search_button"), type="primary", use_container_width=True):
        if st.session_state.global_query.strip():
            st.session_state["run_search"] = True
            st.session_state["query_type"] = dict(QUERY_TYPE_OPTIONS)[query_type_label]
        else:
            st.warning(t("search_enter_warning"))
    force_refresh = st.checkbox(t("force_refresh"), value=False, help=t("force_refresh_help"))
    st.divider()
    st.markdown(f"### \U0001f9e0 {t('tech_stack')}")
    st.caption(f"{get_provider_label()} + LangGraph + Neo4j + ChromaDB")

    # 本次会话累计 LLM 用量 / 成本（demo 用，未来接入 P1-4 telemetry）
    # 优先读 session_state（搜索完成时落进去）；fallback 到模块级 snapshot
    from services.llm import get_usage_snapshot
    _usage = st.session_state.get("last_llm_usage") or get_usage_snapshot()
    if _usage:
        st.divider()
        st.markdown(f"### \U0001f4b0 {t('usage_header')}")
        if _usage.get("cache_hit"):
            st.caption(t("usage_cached"))
        elif _usage.get("calls"):
            col_a, col_b = st.columns(2)
            col_a.metric(t("usage_calls"), _usage["calls"])
            col_a.metric(t("usage_input"), f'{_usage["input_tokens"]:,}')
            col_b.metric(t("usage_cost"), f'${_usage["cost_usd"]:.4f}')
            col_b.metric(t("usage_output"), f'{_usage["output_tokens"]:,}')
            if _usage["by_model"]:
                with st.expander(t("usage_by_model")):
                    for m, stats in _usage["by_model"].items():
                        st.caption(
                            f"`{m}`: calls={stats['calls']} | "
                            f"in={stats['input_tokens']:,} out={stats['output_tokens']:,} | "
                            f"${stats['cost_usd']:.4f}"
                        )
        else:
            st.caption(t("usage_idle"))

# Main content
st.markdown(f'<div class="main-header">{t("app_title")}</div>', unsafe_allow_html=True)
st.markdown(f'<div class="sub-header">{t("main_subheader")}</div>', unsafe_allow_html=True)

# Metrics
col1, col2, col3, col4, col5 = st.columns(5)
col1.metric(f"\U0001f48a {t('metric_drugs_tracked')}", "14+")
col2.metric(f"\U0001f3af {t('metric_targets_count')}", "4")
col3.metric(f"\U0001f4c4 {t('metric_data_sources')}", "5")
col4.metric(f"\U0001f310 {t('metric_markets')}", "US + CN")
col5.metric(f"\U0001f916 {t('metric_ai_engine')}", get_provider_label())

st.divider()

# --- Sidebar Search: with agent-level cache ---
if st.session_state.pop("run_search", False):
    query = st.session_state.global_query.strip()

    from services.cache import get as cache_get, put as cache_put

    # 新一次搜索开始：先清掉旧的用量快照，避免缓存命中时显示上一条 query 的数字
    st.session_state.pop("last_llm_usage", None)

    # Check agent cache first
    cached_agent = None if force_refresh else cache_get("agent_full", query)

    if cached_agent is not None:
        st.toast(t("cache_hit_query", query=query))
        st.session_state["search_result"] = cached_agent["search_result"]
        st.session_state["agent_data"] = cached_agent["agent_data"]
        # 命中缓存这一次没有真实 LLM 调用，标记成本=0 让侧边栏显示一行说明
        st.session_state["last_llm_usage"] = {
            "calls": 0, "input_tokens": 0, "output_tokens": 0,
            "cost_usd": 0.0, "by_model": {}, "cache_hit": True,
        }
        st.rerun()
    else:
        try:
            from agent.graph import run_agent_stream
            from tools.async_helper import iter_async

            qtype = st.session_state.get("query_type", "")
            # 全量报告路径每次都用独立 thread_id，避免被聊天历史污染上下文
            import uuid as _uuid
            report_tid = f"report-{_uuid.uuid4().hex[:12]}"

            result: dict = {}
            with st.status(t("search_running", query=query), expanded=True) as status:
                for ev in iter_async(run_agent_stream(
                    query,
                    force_intent="full_report",
                    force_refresh=force_refresh,
                    query_type=qtype,
                    thread_id=report_tid,
                )):
                    etype = ev.get("type")
                    msg = ev.get("msg", "")
                    if etype == "node_start":
                        status.write(f"⏳ {msg}")
                    elif etype == "node_end":
                        status.write(f"✅ {msg}")
                    elif etype == "error":
                        status.write(f"⚠️ {msg}")
                    elif etype == "final":
                        result = ev.get("state", {}) or {}
                if result:
                    status.update(label=t("search_running", query=query) + " ✓", state="complete")
                else:
                    status.update(label=f"⚠️ {query}", state="error")

            answer = result.get("report_markdown", "")
            if not answer:
                analysis = result.get("analysis", {})
                answer = analysis.get("summary", t("no_results_generated"))

            search_result = {
                "query": query,
                "answer": answer,
                "intent": result.get("intent", ""),
                "drug_names": result.get("drug_names", []),
                "targets": result.get("targets", []),
                "errors": result.get("errors", []),
            }
            agent_data = {
                "query": query,
                "query_type": result.get("query_type", ""),
                "report": answer,
                "report_payload": result.get("report_payload", {}),
                "pubmed_results": result.get("pubmed_results", []),
                "clinical_trials": result.get("clinical_trials", []),
                "patent_results": result.get("patent_results", []),
                "fda_approvals": result.get("fda_approvals", []),
                "nmpa_approvals": result.get("nmpa_approvals", []),
                "entities": result.get("entities", []),
                "relations": result.get("relations", []),
                "drug_names": result.get("drug_names", []),
                "targets": result.get("targets", []),
            }

            st.session_state["search_result"] = search_result
            st.session_state["agent_data"] = agent_data

            # 把本次 run 的 LLM 用量快照存进 session_state，供侧边栏读取。
            # 因为 Streamlit 渲染时侧边栏先于 search 执行，模块级 _usage 还没填入；
            # 改走 session_state 保证侧边栏始终能看到最近一次 run 的成本。
            try:
                from services.llm import get_usage_snapshot as _snap
                st.session_state["last_llm_usage"] = _snap()
            except Exception:  # noqa: BLE001
                pass

            cache_put("agent_full", query, {
                "search_result": search_result,
                "agent_data": agent_data,
            })

            st.session_state["_needs_rerun"] = True
        except Exception as e:
                import traceback
                error_detail = traceback.format_exc()
                st.session_state["search_result"] = {
                    "query": query,
                    "answer": f"{t('error_prefix')}: {str(e)}\n\n```\n{error_detail}\n```",
                    "intent": "",
                    "drug_names": [],
                    "targets": [],
                    "errors": [str(e)],
                }

# Rerun after search completes (outside spinner context)
if st.session_state.pop("_needs_rerun", False):
    st.rerun()

# Display last search result (single slot, no duplicates)
sr = st.session_state.get("search_result")
if sr:
    st.subheader(f"{t('search_label')}: {sr['query']}")
    st.markdown(sr["answer"])

    if sr.get("drug_names") or sr.get("targets") or sr.get("errors"):
        with st.expander(t("agent_details")):
            if sr.get("intent"):
                st.write(f"**{t('intent')}:** {sr['intent']}")
            if sr.get("drug_names"):
                st.write(f"**{t('drugs')}:** {', '.join(sr['drug_names'])}")
            if sr.get("targets"):
                st.write(f"**{t('targets')}:** {', '.join(sr['targets'])}")
            for e in sr.get("errors", []):
                st.warning(e)

    if sr["answer"] and not sr.get("errors"):
        st.download_button(
            f"\U0001f4e5 {t('download_report')}",
            data=sr["answer"],
            file_name=f"{sr['query']}_report.md",
            mime="text/markdown",
        )
    st.divider()

# --- Chat interface (separate from search) ---
if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

prompt = st.chat_input(t("followup"))

if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner(t("agent_running")):
            try:
                from agent.graph import run_agent
                from tools.async_helper import run_async

                # 聊天框走会话级 thread_id，让 messages 在多轮间累积
                result = run_async(run_agent(prompt, thread_id=st.session_state.thread_id))

                answer = result.get("report_markdown", "")
                if not answer:
                    analysis = result.get("analysis", {})
                    answer = analysis.get("summary", t("no_results_generated"))

                st.markdown(answer)
                st.session_state.messages.append({"role": "assistant", "content": answer})

                targets = result.get("targets", [])
                drug_names = result.get("drug_names", [])
                intent = result.get("intent", "")
                errors = result.get("errors", [])
                if targets or drug_names or errors:
                    with st.expander(t("agent_details")):
                        if intent:
                            st.write(f"**{t('intent')}:** {intent}")
                        if drug_names:
                            st.write(f"**{t('drugs')}:** {', '.join(drug_names)}")
                        if targets:
                            st.write(f"**{t('targets')}:** {', '.join(targets)}")
                        for e in errors:
                            st.warning(e)
            except Exception as e:
                error_msg = f"{t('error_prefix')}: {str(e)}"
                st.error(error_msg)
                st.session_state.messages.append({"role": "assistant", "content": error_msg})
