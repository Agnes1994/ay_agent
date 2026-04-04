"""GLP-1 Drug Intelligence Agent - Streamlit Main Page."""

import asyncio

import streamlit as st

st.set_page_config(
    page_title="GLP-1 Drug Intelligence Agent",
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
    .metric-card {
        background: #f8f9fa;
        border-radius: 10px;
        padding: 1.2rem;
        text-align: center;
        border: 1px solid #e0e0e0;
    }
    .stChatMessage {
        border-radius: 12px;
    }
</style>
""", unsafe_allow_html=True)

# Sidebar
with st.sidebar:
    st.markdown("## \U0001f48a GLP-1 Intelligence")
    st.caption("药物文献挖掘 + 竞品分析 Agent")
    st.divider()

    st.markdown("### \u26a1 Quick Actions")
    quick_actions = {
        "\U0001f4da 文献综述": "搜索 GLP-1 受体激动剂最新临床研究文献",
        "\U0001f3ed 竞品管线": "分析 GLP-1 赛道所有在研管线和竞争格局",
        "\U0001f4c4 专利分析": "分析 GLP-1 类药物核心专利格局和到期时间",
        "\U0001f4cb 审批状态": "查询 GLP-1 类药物在 FDA 和 NMPA 的审批状态",
        "\U0001f4ca 完整报告": "生成 GLP-1 受体激动剂完整竞品分析报告",
    }
    for label, query in quick_actions.items():
        if st.button(label, use_container_width=True):
            st.session_state["pending_query"] = query

    st.divider()
    st.markdown("### \U0001f9e0 Tech Stack")
    st.caption("Claude AI + LangGraph + Neo4j + ChromaDB")
    st.caption("Built for pharma competitive intelligence")

# Main content
st.markdown('<div class="main-header">GLP-1 Drug Intelligence Agent</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">AI-powered biomedical literature mining & competitive analysis platform</div>', unsafe_allow_html=True)

# Overview metrics
col1, col2, col3, col4, col5 = st.columns(5)
with col1:
    st.metric("\U0001f48a Drugs Tracked", "14+", help="GLP-1 drugs in our database")
with col2:
    st.metric("\U0001f3af Targets", "4", help="GLP-1R, GIPR, GCGR, Amylin-R")
with col3:
    st.metric("\U0001f4c4 Data Sources", "5", help="PubMed, ClinicalTrials, FDA, NMPA, Patents")
with col4:
    st.metric("\U0001f310 Markets", "US + CN", help="FDA and NMPA coverage")
with col5:
    st.metric("\U0001f916 AI Engine", "Claude", help="Powered by Anthropic Claude")

st.divider()

# Chat interface
if "messages" not in st.session_state:
    st.session_state.messages = []

# Display chat history
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# Handle pending query from sidebar buttons
pending = st.session_state.pop("pending_query", None)
prompt = st.chat_input("输入您的药物分析问题，例如：分析 semaglutide 和 tirzepatide 的竞争格局")
if pending:
    prompt = pending

if prompt:
    # Add user message
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Generate response
    with st.chat_message("assistant"):
        status = st.status("\U0001f50d 正在分析...", expanded=True)

        with status:
            st.write("\U0001f9e0 解析查询意图...")

            try:
                from agent.graph import run_agent

                result = asyncio.run(run_agent(prompt))

                st.write("\U0001f4ca 检索数据源...")
                st.write("\U0001f9ec 构建知识图谱...")
                st.write("\U0001f4dd 生成分析报告...")

                status.update(label="\u2705 分析完成!", state="complete")

                # Display report
                report = result.get("report_markdown", "")
                if report:
                    st.markdown(report)

                # Display charts
                charts = result.get("report_charts", [])
                _render_charts(charts)

                # Display analysis summary if no report
                if not report:
                    analysis = result.get("analysis", {})
                    if isinstance(analysis, dict) and analysis.get("summary"):
                        st.markdown(f"### 分析摘要\n{analysis['summary']}")

                # Store in chat history
                response_text = report or analysis.get("summary", "分析完成，请查看各功能页面了解详情。")
                st.session_state.messages.append({"role": "assistant", "content": response_text})

            except Exception as e:
                status.update(label="\u274c 分析出错", state="error")
                error_msg = f"分析过程中出现错误：{str(e)}\n\n请确认已配置 `.env` 文件中的 API keys。"
                st.error(error_msg)
                st.session_state.messages.append({"role": "assistant", "content": error_msg})


def _render_charts(charts: list[dict]):
    """Render Plotly charts from configuration."""
    import plotly.graph_objects as go

    for chart in charts:
        chart_type = chart.get("type", "")
        data = chart.get("data", {})
        title = chart.get("title", "")

        if chart_type == "funnel" and data.get("phases"):
            fig = go.Figure(go.Funnel(
                y=data["phases"],
                x=data["counts"],
                textinfo="value+percent initial",
            ))
            fig.update_layout(title=title, height=400)
            st.plotly_chart(fig, use_container_width=True)

        elif chart_type == "bar" and data.get("sponsors"):
            fig = go.Figure(go.Bar(
                x=data["counts"],
                y=data["sponsors"],
                orientation="h",
                marker_color="#1a73e8",
            ))
            fig.update_layout(title=title, height=400, yaxis=dict(autorange="reversed"))
            st.plotly_chart(fig, use_container_width=True)

        elif chart_type == "timeline" and data.get("patents"):
            fig = go.Figure()
            for i, p in enumerate(data["patents"]):
                fig.add_trace(go.Bar(
                    x=[1],
                    y=[p["name"]],
                    base=[p["start"]],
                    orientation="h",
                    name=p.get("assignee", ""),
                    showlegend=False,
                    hovertext=f"{p['name']}<br>{p['start']} - {p['end']}",
                ))
            fig.update_layout(title=title, height=max(300, len(data["patents"]) * 40))
            st.plotly_chart(fig, use_container_width=True)

        elif chart_type == "radar" and data.get("drugs"):
            fig = go.Figure()
            categories = data["categories"] + [data["categories"][0]]  # Close the radar
            for drug in data["drugs"]:
                values = drug["values"] + [drug["values"][0]]
                fig.add_trace(go.Scatterpolar(
                    r=values,
                    theta=categories,
                    fill="toself",
                    name=drug["name"],
                ))
            fig.update_layout(
                title=title,
                polar=dict(radialaxis=dict(visible=True, range=[0, 10])),
                height=500,
            )
            st.plotly_chart(fig, use_container_width=True)
