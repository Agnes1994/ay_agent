"""Page 5: Full Competitive Analysis Report."""

import streamlit as st

from services.i18n import t
from services.report_builder import (
    generate_chart_configs,
    generate_report_payload_sync,
    render_report_markdown,
)

st.set_page_config(page_title="Full Report", page_icon="\U0001f4ca", layout="wide")

st.title(f"\U0001f4ca {t('full_report_title')}")
st.caption(t("full_report_caption"))

report_view = st.radio(
    t("report_display"),
    options=[t("report_zh"), t("report_en")],
    horizontal=True,
    index=0,
    key="report_view_mode",
)

st.markdown(t("full_report_intro"))


def _render_charts(charts):
    import plotly.graph_objects as go

    for chart in charts:
        ct, data, title = chart.get("type"), chart.get("data", {}), chart.get("title", "")
        lang_code = "en" if st.session_state.get("ui_lang", "zh") == "en" else "zh"
        chart_title = title.get(lang_code, title.get("en", "")) if isinstance(title, dict) else title
        if ct == "funnel" and data.get("phases"):
            fig = go.Figure(go.Funnel(y=data["phases"], x=data["counts"], textinfo="value+percent initial"))
            fig.update_layout(title=chart_title, height=400)
            st.plotly_chart(fig, width="stretch")
        elif ct == "bar" and data.get("sponsors"):
            fig = go.Figure(go.Bar(x=data["counts"], y=data["sponsors"], orientation="h", marker_color="#1a73e8"))
            fig.update_layout(title=chart_title, height=400, yaxis=dict(autorange="reversed"))
            st.plotly_chart(fig, width="stretch")
        elif ct == "radar" and data.get("drugs"):
            fig = go.Figure()
            categories = data["categories"].get(lang_code, data["categories"].get("en", [])) if isinstance(data.get("categories"), dict) else data["categories"]
            cats = categories + [categories[0]]
            for d in data["drugs"]:
                name = d["name"].get(lang_code, d["name"].get("en", "")) if isinstance(d.get("name"), dict) else d["name"]
                fig.add_trace(go.Scatterpolar(r=d["values"] + [d["values"][0]], theta=cats, fill="toself", name=name))
            fig.update_layout(title=chart_title, height=500, polar=dict(radialaxis=dict(visible=True, range=[0, 10])))
            st.plotly_chart(fig, width="stretch")


def _report_seed_query(report_query: str) -> str:
    value = (report_query or "").strip()
    return value or "GLP-1 receptor agonist"


def _render_report(payload: dict, fallback_markdown: str = "", key_suffix: str = "default") -> str:
    report_view = st.session_state.get("report_view_mode", t("report_zh"))
    lang_code = "en" if report_view == t("report_en") else "zh"
    if payload:
        st.markdown(render_report_markdown(payload, language=lang_code))
    elif fallback_markdown:
        st.markdown(fallback_markdown)
    else:
        st.info(t("report_no_content"))
    return lang_code


st.divider()

agent_data = st.session_state.get("agent_data", {})
if agent_data.get("report") or agent_data.get("report_payload"):
    st.success(t("report_from_global", query=agent_data.get("query", "")))
    agent_lang = _render_report(
        agent_data.get("report_payload", {}),
        fallback_markdown=agent_data.get("report", ""),
        key_suffix="agent",
    )

    col1, col2, col3, col4 = st.columns(4)
    col1.metric(t("literature_metric"), len(agent_data.get("pubmed_results", [])))
    col2.metric(t("trials_metric"), len(agent_data.get("clinical_trials", [])))
    col3.metric(t("patents_metric"), len(agent_data.get("patent_results", [])))
    col4.metric(t("nmpa_records"), len(agent_data.get("nmpa_approvals", [])))

    synced_charts = generate_chart_configs(agent_data)
    if synced_charts:
        st.subheader(f"\U0001f4c8 {t('visualizations')}")
        _render_charts(synced_charts)

    download_payload = agent_data.get("report_payload", {})
    download_markdown = render_report_markdown(download_payload, language=agent_lang) if download_payload else agent_data.get("report", "")
    st.download_button(
        f"\U0001f4e5 {t('download_report')}",
        data=download_markdown,
        file_name=f"{agent_data.get('query', 'report')}_report.md",
        mime="text/markdown",
    )
    st.divider()
    st.caption(t("or_generate"))

global_q = st.session_state.get("global_query", "")
report_query = st.text_input(t("report_topic"), value=global_q if global_q else "")

CACHE_TTL_OPTIONS = {
    t("cache_1_day"): 86400,
    t("cache_3_days"): 259200,
    t("cache_7_days"): 604800,
    t("cache_30_days"): 2592000,
}
col_cache1, col_cache2 = st.columns([3, 1])
with col_cache1:
    cache_ttl_label = st.selectbox(t("cache_validity"), list(CACHE_TTL_OPTIONS.keys()), index=2)
with col_cache2:
    force_refresh = st.checkbox(t("force_refresh"), value=False, help=t("report_force_refresh_help"))

cache_ttl = CACHE_TTL_OPTIONS[cache_ttl_label]

if st.button(f"\U0001f680 {t('generate_report')}", type="primary"):
    progress = st.progress(0, text=t("report_init"))

    try:
        from services.cache import get as cache_get, put as cache_put
        from services.query_mapper import map_query_sync
        from tools import clinicaltrials, fda, nmpa, patents, pubmed
        from tools.async_helper import run_async

        ttl = 0 if force_refresh else cache_ttl
        seed_query = _report_seed_query(report_query)
        mapped = map_query_sync(seed_query, query_type=st.session_state.get("query_type", ""))
        mapped_drugs = mapped.get("drug_names", [])
        mapped_targets = mapped.get("targets", [])
        search_query = mapped.get("search_query", seed_query)

        progress.progress(10, text=f"\U0001f4da {t('report_search_pubmed')}")
        pubmed_results = cache_get("pubmed", report_query, ttl=ttl)
        if pubmed_results is None:
            try:
                pubmed_results = run_async(pubmed.search_and_fetch(search_query, 10))
            except Exception:
                pubmed_results = []
            cache_put("pubmed", report_query, pubmed_results)
        else:
            st.toast(t("pubmed_cached"))

        progress.progress(25, text=f"\U0001f3ed {t('report_search_trials')}")
        trial_results = cache_get("trials", report_query, ttl=ttl)
        if trial_results is None:
            try:
                search_terms = mapped_drugs or [search_query]
                seen_nct = set()
                trial_results = []
                for term in search_terms:
                    for t in run_async(clinicaltrials.search_studies(term)):
                        if t["nct_id"] not in seen_nct:
                            seen_nct.add(t["nct_id"])
                            trial_results.append(t)
                if not trial_results and mapped_targets:
                    for t in run_async(clinicaltrials.search_studies(" OR ".join(mapped_targets))):
                        if t["nct_id"] not in seen_nct:
                            seen_nct.add(t["nct_id"])
                            trial_results.append(t)
            except Exception:
                trial_results = []
            cache_put("trials", report_query, trial_results)
        else:
            st.toast(t("trials_cached"))

        progress.progress(40, text=f"\U0001f4c4 {t('report_search_patents')}")
        patent_results = cache_get("patents", report_query, ttl=ttl)
        if patent_results is None:
            patent_results = run_async(patents.search(search_query))
            cache_put("patents", report_query, patent_results)
        else:
            st.toast(t("patents_cached"))

        progress.progress(50, text=f"\U0001f4cb {t('report_search_reg')}")
        nmpa_results = cache_get("nmpa", report_query, ttl=ttl)
        if nmpa_results is None:
            nmpa_results = run_async(nmpa.get_all())
            cache_put("nmpa", report_query, nmpa_results)
        else:
            st.toast(t("nmpa_cached"))

        fda_results = cache_get("fda", report_query, ttl=ttl)
        if fda_results is None:
            fda_results = []
            drug_terms = mapped_drugs or [search_query]
            if search_query.lower() == "glp-1 receptor agonist":
                drug_terms = ["semaglutide", "tirzepatide", "liraglutide"]
            for drug in drug_terms:
                try:
                    fda_results.extend(run_async(fda.search_approvals(drug)))
                except Exception:
                    pass
            cache_put("fda", report_query, fda_results)
        else:
            st.toast(t("fda_cached"))

        progress.progress(65, text=f"\U0001f9e0 {t('report_gen_ai')}")
        report_title = report_query.strip() or search_query
        report_payload = cache_get("report_payload", report_query, ttl=ttl)
        if report_payload is None:
            report_payload = generate_report_payload_sync({
                "query": report_title,
                "pubmed_results": pubmed_results,
                "clinical_trials": trial_results,
                "patent_results": patent_results,
                "fda_approvals": fda_results,
                "nmpa_approvals": nmpa_results,
                "analysis": agent_data.get("analysis", {}),
            })
            cache_put("report_payload", report_query, report_payload)
        else:
            st.toast(t("report_cached"))

        progress.progress(90, text=f"\U0001f4c8 {t('report_gen_charts')}")
        charts = generate_chart_configs({"clinical_trials": trial_results, "patent_results": patent_results})
        report_markdown = render_report_markdown(report_payload, language="zh")

        st.session_state["local_report_payload"] = report_payload
        st.session_state["local_report_markdown"] = report_markdown
        st.session_state["local_report_charts"] = charts
        st.session_state["local_report_stats"] = {
            "pubmed_results": pubmed_results,
            "clinical_trials": trial_results,
            "patent_results": patent_results,
            "nmpa_approvals": nmpa_results,
        }
        progress.progress(100, text=f"\u2705 {t('report_complete')}")

    except Exception as e:
        progress.progress(100, text=f"\u274c {t('report_error')}")
        st.error(t("report_generation_failed", e=str(e)))
        st.info(t("report_env_hint"))

local_payload = st.session_state.get("local_report_payload", {})
if local_payload:
    st.markdown("---")
    local_lang = _render_report(
        local_payload,
        fallback_markdown=st.session_state.get("local_report_markdown", ""),
        key_suffix="local",
    )

    charts = st.session_state.get("local_report_charts", [])
    if charts:
        st.subheader(f"\U0001f4c8 {t('visualizations')}")
        _render_charts(charts)

    stats = st.session_state.get("local_report_stats", {})
    st.markdown("---")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric(t("literature_metric"), len(stats.get("pubmed_results", [])))
    col2.metric(t("trials_metric"), len(stats.get("clinical_trials", [])))
    col3.metric(t("patents_metric"), len(stats.get("patent_results", [])))
    col4.metric(t("nmpa_records"), len(stats.get("nmpa_approvals", [])))

    st.download_button(
        f"\U0001f4e5 {t('download_markdown')}",
        data=render_report_markdown(local_payload, language=local_lang),
        file_name=f"{report_query or 'report'}_{local_lang}.md",
        mime="text/markdown",
    )
