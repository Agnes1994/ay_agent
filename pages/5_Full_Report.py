"""Page 5: Full Competitive Analysis Report."""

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
5. AI-powered competitive analysis & report generation
""")

st.divider()

report_query = st.text_input("Report topic", value="GLP-1 受体激动剂完整竞品分析")

if st.button("\U0001f680 Generate Full Report", type="primary"):
    progress = st.progress(0, text="Initializing...")

    try:
        from tools import pubmed, clinicaltrials, fda, nmpa, patents
        from tools.async_helper import run_async
        from services.report_builder import generate_chart_configs

        import anthropic
        from config.settings import settings

        # Step 1: Gather data
        progress.progress(10, text="\U0001f4da Searching PubMed...")
        try:
            pubmed_results = run_async(pubmed.search_and_fetch("GLP-1 receptor agonist", 10))
        except Exception:
            pubmed_results = []

        progress.progress(25, text="\U0001f3ed Searching ClinicalTrials.gov...")
        try:
            trial_results = run_async(clinicaltrials.search_studies("GLP-1 receptor agonist"))
        except Exception:
            trial_results = []

        progress.progress(40, text="\U0001f4c4 Searching patents...")
        patent_results = run_async(patents.search("GLP-1"))

        progress.progress(50, text="\U0001f4cb Checking regulatory status...")
        nmpa_results = run_async(nmpa.get_all())
        fda_results = []
        for drug in ["semaglutide", "tirzepatide", "liraglutide"]:
            try:
                fda_results.extend(run_async(fda.search_approvals(drug)))
            except Exception:
                pass

        progress.progress(65, text="\U0001f9e0 AI generating report...")

        # Step 2: Build context for Claude
        context_parts = []
        if pubmed_results:
            context_parts.append(f"## Literature ({len(pubmed_results)} articles)")
            for a in pubmed_results[:8]:
                context_parts.append(f"- [{a.get('pmid')}] {a.get('title', '')}")
        if trial_results:
            context_parts.append(f"\n## Clinical Trials ({len(trial_results)} studies)")
            for t in trial_results[:15]:
                context_parts.append(f"- {t.get('nct_id')}: {t.get('title','')} | {t.get('phase','')} | {t.get('sponsor','')}")
        if patent_results:
            context_parts.append(f"\n## Patents ({len(patent_results)})")
            for p in patent_results:
                context_parts.append(f"- {p.get('patent_id')}: {p.get('title','')} | Expiry: {p.get('expiry_estimate','')}")
        if nmpa_results:
            context_parts.append(f"\n## NMPA ({len(nmpa_results)})")
            for n in nmpa_results:
                context_parts.append(f"- {n.get('drug_name','')} | {n.get('company','')} | {n.get('status','')}")

        context = "\n".join(context_parts)

        # Step 3: Generate report
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        from datetime import datetime
        resp = client.messages.create(
            model=settings.claude_model,
            max_tokens=4000,
            system="You are a senior pharmaceutical analyst. Generate a comprehensive competitive intelligence report in Chinese with English terminology in parentheses. Use Markdown tables and bullet points.",
            messages=[{"role": "user", "content": f"Based on this data, generate a GLP-1 competitive report:\n\n{context}\n\nSections: 1.执行摘要 2.市场概览 3.竞品管线 4.专利格局 5.中国市场(NMPA) 6.战略建议"}],
        )

        report = f"# GLP-1 竞品分析报告\n**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n---\n\n" + resp.content[0].text

        progress.progress(90, text="\U0001f4c8 Generating charts...")

        # Charts
        data = {"clinical_trials": trial_results, "patent_results": patent_results}
        charts = generate_chart_configs(data)

        progress.progress(100, text="\u2705 Report complete!")

        # Display
        st.markdown("---")
        st.markdown(report)

        if charts:
            st.subheader("\U0001f4c8 Visualizations")
            _render_charts(charts)

        # Stats
        st.markdown("---")
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Literature", len(pubmed_results))
        col2.metric("Trials", len(trial_results))
        col3.metric("Patents", len(patent_results))
        col4.metric("NMPA Records", len(nmpa_results))

        st.download_button("\U0001f4e5 Download Report (Markdown)", data=report, file_name="glp1_report.md", mime="text/markdown")

    except Exception as e:
        progress.progress(100, text="\u274c Error")
        st.error(f"Report generation failed: {str(e)}")
        st.info("Make sure ANTHROPIC_API_KEY is set in your .env file.")


def _render_charts(charts):
    import plotly.graph_objects as go
    for chart in charts:
        ct, data, title = chart.get("type"), chart.get("data", {}), chart.get("title", "")
        if ct == "funnel" and data.get("phases"):
            fig = go.Figure(go.Funnel(y=data["phases"], x=data["counts"], textinfo="value+percent initial"))
            fig.update_layout(title=title, height=400)
            st.plotly_chart(fig, width='stretch')
        elif ct == "bar" and data.get("sponsors"):
            fig = go.Figure(go.Bar(x=data["counts"], y=data["sponsors"], orientation="h", marker_color="#1a73e8"))
            fig.update_layout(title=title, height=400, yaxis=dict(autorange="reversed"))
            st.plotly_chart(fig, width='stretch')
        elif ct == "radar" and data.get("drugs"):
            fig = go.Figure()
            cats = data["categories"] + [data["categories"][0]]
            for d in data["drugs"]:
                fig.add_trace(go.Scatterpolar(r=d["values"]+[d["values"][0]], theta=cats, fill="toself", name=d["name"]))
            fig.update_layout(title=title, height=500, polar=dict(radialaxis=dict(visible=True, range=[0, 10])))
            st.plotly_chart(fig, width='stretch')
