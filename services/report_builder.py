"""Report builder - generates bilingual report payloads and Markdown views."""

from __future__ import annotations

import json
from datetime import datetime

from services.llm import generate_text, generate_text_sync, get_provider_label

REPORT_SYSTEM_PROMPT = """You are a senior pharmaceutical analyst generating a competitive intelligence report.

Return ONLY valid JSON with this structure:
{
  "title": {"zh": "string", "en": "string"},
  "sections": [
    {
      "id": "executive_summary",
      "title": {"zh": "string", "en": "string"},
      "content": {"zh": "markdown string", "en": "markdown string"}
    }
  ]
}

Rules:
- Generate matching Chinese and English content from the same underlying facts.
- Keep the two languages semantically aligned section by section.
- Use Markdown formatting in each content field when helpful.
- Do not wrap the JSON in code fences.
- Include these section ids in order:
  executive_summary
  market_overview
  pipeline_analysis
  clinical_comparison
  patent_landscape
  china_regulatory
  literature_findings
  strategic_recommendations
"""

SECTION_LABELS = {
    "executive_summary": {"zh": "执行摘要", "en": "Executive Summary"},
    "market_overview": {"zh": "市场概览", "en": "Market Overview"},
    "pipeline_analysis": {"zh": "竞品管线分析", "en": "Pipeline Analysis"},
    "clinical_comparison": {"zh": "临床数据对比", "en": "Clinical Data Comparison"},
    "patent_landscape": {"zh": "专利格局", "en": "Patent Landscape"},
    "china_regulatory": {"zh": "中国监管状态", "en": "China Regulatory Status"},
    "literature_findings": {"zh": "关键文献发现", "en": "Key Literature Findings"},
    "strategic_recommendations": {"zh": "战略建议", "en": "Strategic Recommendations"},
}


def _strip_json_fence(content: str) -> str:
    if "```json" in content:
        return content.split("```json", 1)[1].split("```", 1)[0]
    if "```" in content:
        return content.split("```", 1)[1].split("```", 1)[0]
    return content


def _build_report_context(data: dict) -> str:
    parts = []

    articles = data.get("pubmed_results", [])
    if articles:
        parts.append(f"## Literature Data ({len(articles)} articles)")
        for article in articles[:10]:
            parts.append(
                f"- [{article.get('pmid')}] {article.get('title', '')} "
                f"({article.get('journal', '')}, {article.get('date', '')})"
            )

    trials = data.get("clinical_trials", [])
    if trials:
        parts.append(f"\n## Clinical Trials ({len(trials)} studies)")
        for trial in trials[:20]:
            parts.append(
                f"- {trial.get('nct_id', '')}: {trial.get('title', '')} | "
                f"Phase: {trial.get('phase', '')} | Status: {trial.get('status', '')} | "
                f"Sponsor: {trial.get('sponsor', '')}"
            )

    patents = data.get("patent_results", [])
    if patents:
        parts.append(f"\n## Patents ({len(patents)} patents)")
        for patent in patents[:20]:
            parts.append(
                f"- {patent.get('patent_id', '')}: {patent.get('title', '')} | "
                f"Assignee: {patent.get('assignee', '')} | "
                f"Expiry: {patent.get('expiry_estimate', '')}"
            )

    fda = data.get("fda_approvals", [])
    if fda:
        parts.append(f"\n## FDA Approvals ({len(fda)} records)")
        for approval in fda[:15]:
            parts.append(
                f"- {approval.get('drug_name', '')} ({approval.get('generic_name', '')}) | "
                f"Sponsor: {approval.get('sponsor', '')} | "
                f"Approved: {approval.get('approval_date', '')}"
            )

    nmpa = data.get("nmpa_approvals", [])
    if nmpa:
        parts.append(f"\n## NMPA Approvals ({len(nmpa)} records)")
        for approval in nmpa[:15]:
            parts.append(
                f"- {approval.get('drug_name', '')} ({approval.get('brand_name', '')}) | "
                f"{approval.get('company', '')} | {approval.get('approval_date', '')} | "
                f"{approval.get('indication', '')}"
            )

    analysis = data.get("analysis", {})
    if analysis:
        parts.append(f"\n## AI Analysis Summary\n{analysis.get('summary', '')}")

    return "\n".join(parts)


def _normalize_payload(payload: dict, query: str) -> dict:
    title = payload.get("title") or {}
    sections = payload.get("sections") or []
    normalized_sections = []

    for section in sections:
        section_id = section.get("id", "")
        labels = SECTION_LABELS.get(section_id, {"zh": section_id, "en": section_id})
        section_title = section.get("title") or {}
        content = section.get("content") or {}
        normalized_sections.append(
            {
                "id": section_id,
                "title": {
                    "zh": section_title.get("zh") or labels["zh"],
                    "en": section_title.get("en") or labels["en"],
                },
                "content": {
                    "zh": content.get("zh", "").strip(),
                    "en": content.get("en", "").strip(),
                },
            }
        )

    return {
        "title": {
            "zh": title.get("zh") or f"{query} 竞品分析报告",
            "en": title.get("en") or f"{query} Competitive Intelligence Report",
        },
        "sections": normalized_sections,
    }


async def generate_report_payload(data: dict) -> dict:
    query = data.get("query", "the queried drug/target")
    context = _build_report_context(data)
    raw = await generate_text(
        system=REPORT_SYSTEM_PROMPT,
        max_tokens=5000,
        user=f"Generate the bilingual report payload for: {query}\n\n{context}",
    )
    try:
        payload = json.loads(_strip_json_fence(raw).strip())
    except json.JSONDecodeError:
        payload = {
            "title": {"zh": f"{query} 竞品分析报告", "en": f"{query} Competitive Intelligence Report"},
            "sections": [],
        }
    return _normalize_payload(payload, query)


def generate_report_payload_sync(data: dict) -> dict:
    query = data.get("query", "the queried drug/target")
    context = _build_report_context(data)
    raw = generate_text_sync(
        system=REPORT_SYSTEM_PROMPT,
        max_tokens=5000,
        user=f"Generate the bilingual report payload for: {query}\n\n{context}",
    )
    try:
        payload = json.loads(_strip_json_fence(raw).strip())
    except json.JSONDecodeError:
        payload = {
            "title": {"zh": f"{query} 竞品分析报告", "en": f"{query} Competitive Intelligence Report"},
            "sections": [],
        }
    return _normalize_payload(payload, query)


def render_report_markdown(payload: dict, language: str = "zh") -> str:
    lang = "en" if language == "en" else "zh"
    title = (payload.get("title") or {}).get(lang, "Report")
    generated_at_label = "Generated At" if lang == "en" else "生成时间"
    data_sources_label = "Data Sources" if lang == "en" else "数据来源"
    engine_label = "Analysis Engine" if lang == "en" else "分析引擎"

    lines = [
        f"# {title}",
        "",
        f"**{generated_at_label}**: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"**{data_sources_label}**: PubMed, ClinicalTrials.gov, FDA, NMPA, Patent databases",
        f"**{engine_label}**: {get_provider_label()} + Knowledge Graph",
        "",
        "---",
        "",
    ]

    for section in payload.get("sections", []):
        section_title = (section.get("title") or {}).get(lang, section.get("id", ""))
        content = (section.get("content") or {}).get(lang, "").strip()
        if not section_title and not content:
            continue
        lines.append(f"## {section_title}")
        lines.append("")
        if content:
            lines.append(content)
            lines.append("")

    return "\n".join(lines).strip() + "\n"


async def generate_full_report(data: dict, language: str = "zh") -> str:
    payload = await generate_report_payload(data)
    return render_report_markdown(payload, language=language)


def generate_chart_configs(data: dict) -> list[dict]:
    """Generate Plotly chart configurations from data."""
    charts = []

    trials = data.get("clinical_trials", [])
    if trials:
        phase_counts = {}
        for trial in trials:
            phase = trial.get("phase", "Unknown")
            phase_counts[phase] = phase_counts.get(phase, 0) + 1

        charts.append(
            {
                "type": "funnel",
                "title": {"zh": "按阶段划分的临床管线", "en": "Clinical Pipeline by Phase"},
                "data": {
                    "phases": list(phase_counts.keys()),
                    "counts": list(phase_counts.values()),
                },
            }
        )

        sponsor_counts = {}
        for trial in trials:
            sponsor = trial.get("sponsor", "Unknown")
            sponsor_counts[sponsor] = sponsor_counts.get(sponsor, 0) + 1
        top_sponsors = sorted(sponsor_counts.items(), key=lambda x: -x[1])[:10]

        charts.append(
            {
                "type": "bar",
                "title": {"zh": "主要管线申办方", "en": "Top Sponsors in Pipeline"},
                "data": {
                    "sponsors": [item[0] for item in top_sponsors],
                    "counts": [item[1] for item in top_sponsors],
                },
            }
        )

    patents = data.get("patent_results", [])
    if patents:
        charts.append(
            {
                "type": "timeline",
                "title": {"zh": "专利格局时间线", "en": "Patent Landscape Timeline"},
                "data": {
                    "patents": [
                        {
                            "name": f"{patent.get('drug', '')} - {patent.get('patent_id', '')}",
                            "start": patent.get("filing_date", ""),
                            "end": patent.get("expiry_estimate", ""),
                            "assignee": patent.get("assignee", ""),
                        }
                        for patent in patents
                        if patent.get("filing_date") and patent.get("expiry_estimate")
                    ],
                },
            }
        )

    charts.append(
        {
            "type": "radar",
            "title": {"zh": "种子药物对比", "en": "Seed Drug Comparison"},
            "data": {
                "categories": {
                    "zh": ["HbA1c 降幅", "减重效果", "心血管获益", "口服可及性", "给药便利性", "安全性特征"],
                    "en": ["HbA1c Reduction", "Weight Loss", "CV Benefit", "Oral Availability", "Dosing Convenience", "Safety Profile"],
                },
                "drugs": [
                    {"name": {"zh": "司美格鲁肽", "en": "Semaglutide"}, "values": [9, 9, 8, 7, 8, 7]},
                    {"name": {"zh": "替尔泊肽", "en": "Tirzepatide"}, "values": [10, 10, 7, 3, 8, 7]},
                    {"name": {"zh": "利拉鲁肽", "en": "Liraglutide"}, "values": [7, 6, 8, 3, 5, 8]},
                    {"name": {"zh": "度拉糖肽", "en": "Dulaglutide"}, "values": [7, 5, 7, 3, 9, 8]},
                ],
            },
        }
    )

    return charts
