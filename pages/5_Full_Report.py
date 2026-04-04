"""Page 5: Full Competitive Analysis Report."""

import asyncio

import streamlit as st

st.set_page_config(page_title="Full Report", page_icon="\U0001f4ca", layout="wide")

st.title("\U0001f4ca Full Competitive Analysis Report")
st.caption("One-click comprehensive GLP-1 competitive intelligence report")

st.markdown("""
This page generates a **complete competitive analysis report** by:
1. Searching PubMed for latest literature
2. Querying ClinicalTrials.gov for pipeline data
3. Analyzing patent landscape
4. Checking FDA & NMPA regulatory status
5. Building knowledge graph entities & relationships
6. AI-powered competitive analysis
7. Generating formatted report with charts
""")

st.divider()

# Report generation
report_query = st.text_input(
    "Report topic",
    value="GLP-1 受体激动剂完整竞品分析",
    help="Describe what the report should focus on",
)

if st.button("\U0001f680 Generate Full Report", type="primary"):
    progress = st.progress(0, text="Initializing...")

    try:
        from agent.graph import run_agent

        progress.progress(10, text="\U0001f9e0 Parsing query intent...")

        # Run the full agent pipeline
        result = asyncio.run(run_agent(f"生成完整竞品分析报告: {report_query}"))

        progress.progress(80, text="\U0001f4dd Formatting report...")

        report = result.get("report_markdown", "")
        charts = result.get("report_charts", [])
        analysis = result.get("analysis", {})

        progress.progress(100, text="\u2705 Report complete!")

        # Display report
        if report:
            st.markdown("---")
            st.markdown(report)

        # Display charts
        if charts:
            st.markdown("---")
            st.subheader("\U0001f4c8 Charts & Visualizations")
            _render_charts(charts)

        # Analysis details
        if analysis:
            with st.expander("\U0001f9e0 AI Analysis Details (JSON)"):
                st.json(analysis)

        # Data summary
        st.markdown("---")
        st.subheader("\U0001f4cb Data Summary")
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Literature", len(result.get("pubmed_results", [])))
        with col2:
            st.metric("Clinical Trials", len(result.get("clinical_trials", [])))
        with col3:
            st.metric("Patents", len(result.get("patent_results", [])))
        with col4:
            st.metric("Entities Extracted", len(result.get("entities", [])))

        # Download
        if report:
            st.download_button(
                "\U0001f4e5 Download Report (Markdown)",
                data=report,
                file_name="glp1_competitive_report.md",
                mime="text/markdown",
            )

        # Errors
        errors = result.get("errors", [])
        if errors:
            with st.expander("\u26a0\ufe0f Warnings"):
                for err in errors:
                    st.warning(err)

    except Exception as e:
        progress.progress(100, text="\u274c Error")
        st.error(f"Report generation failed: {str(e)}")
        st.info("Make sure ANTHROPIC_API_KEY is set in your .env file.")


def _render_charts(charts: list[dict]):
    """Render Plotly charts."""
    import plotly.graph_objects as go

    for chart in charts:
        chart_type = chart.get("type", "")
        data = chart.get("data", {})
        title = chart.get("title", "")

        if chart_type == "funnel" and data.get("phases"):
            fig = go.Figure(go.Funnel(
                y=data["phases"], x=data["counts"],
                textinfo="value+percent initial",
            ))
            fig.update_layout(title=title, height=400)
            st.plotly_chart(fig, use_container_width=True)

        elif chart_type == "bar" and data.get("sponsors"):
            fig = go.Figure(go.Bar(
                x=data["counts"], y=data["sponsors"],
                orientation="h", marker_color="#1a73e8",
            ))
            fig.update_layout(title=title, height=400, yaxis=dict(autorange="reversed"))
            st.plotly_chart(fig, use_container_width=True)

        elif chart_type == "radar" and data.get("drugs"):
            fig = go.Figure()
            cats = data["categories"] + [data["categories"][0]]
            for drug in data["drugs"]:
                vals = drug["values"] + [drug["values"][0]]
                fig.add_trace(go.Scatterpolar(r=vals, theta=cats, fill="toself", name=drug["name"]))
            fig.update_layout(
                title=title, height=500,
                polar=dict(radialaxis=dict(visible=True, range=[0, 10])),
            )
            st.plotly_chart(fig, use_container_width=True)
