"""Report builder - generates Markdown reports from analysis results."""

from datetime import datetime

import anthropic

from config.settings import settings

REPORT_SYSTEM_PROMPT = """You are a senior pharmaceutical analyst generating a competitive intelligence report on GLP-1 receptor agonists. Write in professional, concise language suitable for executive review.

Structure the report with clear sections, tables, and bullet points. Include both English drug names and Chinese translations where appropriate. Use Markdown formatting.

For data tables, use Markdown table syntax. For key insights, use bold text and bullet points."""


async def generate_full_report(data: dict) -> str:
    """
    Generate a comprehensive competitive analysis report.

    Args:
        data: Dict containing results from all data sources:
            - pubmed_results, clinical_trials, patent_results
            - fda_approvals, nmpa_approvals
            - analysis (from analyst node)
            - entities, relations (from KG)
    """
    # Build data context for the report
    context = _build_report_context(data)

    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    response = await client.messages.create(
        model=settings.claude_model,
        max_tokens=4000,
        system=REPORT_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": f"""Based on the following data, generate a comprehensive GLP-1 competitive intelligence report.

{context}

## Report Structure Required:
1. 执行摘要 (Executive Summary)
2. 市场概览 - 已上市药物 (Market Overview - Approved Drugs)
3. 竞品管线分析 (Pipeline Analysis)
4. 临床数据对比 (Clinical Data Comparison)
5. 专利格局 (Patent Landscape)
6. 中国市场监管状态 (China Regulatory Status - NMPA)
7. 关键文献发现 (Key Literature Findings)
8. 战略建议 (Strategic Recommendations)

Generate the report in Chinese with English terminology in parentheses. Use tables where appropriate.""",
            }
        ],
    )

    report = response.content[0].text

    # Add header
    header = f"""# GLP-1 受体激动剂竞品分析报告
# GLP-1 Receptor Agonist Competitive Intelligence Report

**生成时间**: {datetime.now().strftime("%Y-%m-%d %H:%M")}
**数据来源**: PubMed, ClinicalTrials.gov, FDA, NMPA, Patent databases
**分析引擎**: Claude AI + Knowledge Graph

---

"""
    return header + report


def _build_report_context(data: dict) -> str:
    """Build a structured context string from all data sources."""
    parts = []

    # Literature
    articles = data.get("pubmed_results", [])
    if articles:
        parts.append(f"## Literature Data ({len(articles)} articles)")
        for a in articles[:10]:
            parts.append(f"- [{a.get('pmid')}] {a.get('title', '')} ({a.get('journal', '')}, {a.get('date', '')})")

    # Clinical Trials
    trials = data.get("clinical_trials", [])
    if trials:
        parts.append(f"\n## Clinical Trials ({len(trials)} studies)")
        for t in trials[:20]:
            parts.append(f"- {t.get('nct_id', '')}: {t.get('title', '')} | Phase: {t.get('phase', '')} | Status: {t.get('status', '')} | Sponsor: {t.get('sponsor', '')}")

    # Patents
    patents = data.get("patent_results", [])
    if patents:
        parts.append(f"\n## Patents ({len(patents)} patents)")
        for p in patents:
            parts.append(f"- {p.get('patent_id', '')}: {p.get('title', '')} | Assignee: {p.get('assignee', '')} | Expiry: {p.get('expiry_estimate', '')}")

    # FDA
    fda = data.get("fda_approvals", [])
    if fda:
        parts.append(f"\n## FDA Approvals ({len(fda)} records)")
        for f_ in fda:
            parts.append(f"- {f_.get('drug_name', '')} ({f_.get('generic_name', '')}) | Sponsor: {f_.get('sponsor', '')} | Approved: {f_.get('approval_date', '')}")

    # NMPA
    nmpa = data.get("nmpa_approvals", [])
    if nmpa:
        parts.append(f"\n## NMPA Approvals ({len(nmpa)} records)")
        for n in nmpa:
            parts.append(f"- {n.get('drug_name', '')} ({n.get('brand_name', '')}) | {n.get('company', '')} | {n.get('approval_date', '')} | {n.get('indication', '')}")

    # Existing analysis
    analysis = data.get("analysis", {})
    if analysis:
        parts.append(f"\n## AI Analysis Summary\n{analysis.get('summary', '')}")

    return "\n".join(parts)


def generate_chart_configs(data: dict) -> list[dict]:
    """Generate Plotly chart configurations from data."""
    charts = []

    # 1. Pipeline Phase Distribution
    trials = data.get("clinical_trials", [])
    if trials:
        phase_counts = {}
        for t in trials:
            phase = t.get("phase", "Unknown")
            phase_counts[phase] = phase_counts.get(phase, 0) + 1

        charts.append({
            "type": "funnel",
            "title": "GLP-1 Clinical Pipeline by Phase",
            "data": {
                "phases": list(phase_counts.keys()),
                "counts": list(phase_counts.values()),
            },
        })

    # 2. Sponsor Distribution
    if trials:
        sponsor_counts = {}
        for t in trials:
            sponsor = t.get("sponsor", "Unknown")
            sponsor_counts[sponsor] = sponsor_counts.get(sponsor, 0) + 1
        top_sponsors = sorted(sponsor_counts.items(), key=lambda x: -x[1])[:10]

        charts.append({
            "type": "bar",
            "title": "Top Sponsors in GLP-1 Pipeline",
            "data": {
                "sponsors": [s[0] for s in top_sponsors],
                "counts": [s[1] for s in top_sponsors],
            },
        })

    # 3. Patent Timeline
    patents = data.get("patent_results", [])
    if patents:
        charts.append({
            "type": "timeline",
            "title": "GLP-1 Patent Landscape Timeline",
            "data": {
                "patents": [
                    {
                        "name": f"{p.get('drug', '')} - {p.get('patent_id', '')}",
                        "start": p.get("filing_date", ""),
                        "end": p.get("expiry_estimate", ""),
                        "assignee": p.get("assignee", ""),
                    }
                    for p in patents
                    if p.get("filing_date") and p.get("expiry_estimate")
                ],
            },
        })

    # 4. Drug comparison radar (from seed data)
    charts.append({
        "type": "radar",
        "title": "GLP-1 Drug Comparison",
        "data": {
            "categories": ["HbA1c Reduction", "Weight Loss", "CV Benefit", "Oral Availability", "Dosing Convenience", "Safety Profile"],
            "drugs": [
                {"name": "Semaglutide", "values": [9, 9, 8, 7, 8, 7]},
                {"name": "Tirzepatide", "values": [10, 10, 7, 3, 8, 7]},
                {"name": "Liraglutide", "values": [7, 6, 8, 3, 5, 8]},
                {"name": "Dulaglutide", "values": [7, 5, 7, 3, 9, 8]},
            ],
        },
    })

    return charts
