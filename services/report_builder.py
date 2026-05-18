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
    "evidence_appendix": {"zh": "证据索引", "en": "Evidence Index"},
    "kg_summary": {"zh": "知识图谱摘要", "en": "Knowledge Graph Summary"},
}


def _evidence_link(source: str, eid: str) -> str:
    """把 (source, id) 渲染成可点击 Markdown 链接。"""
    src = (source or "").lower()
    eid = (eid or "").strip()
    if not eid:
        return ""
    if src == "pubmed":
        return f"[PMID:{eid}](https://pubmed.ncbi.nlm.nih.gov/{eid}/)"
    if src == "trial":
        return f"[{eid}](https://clinicaltrials.gov/study/{eid})"
    if src == "patent":
        # SerpAPI / Google Patents
        return f"[{eid}](https://patents.google.com/patent/{eid})"
    if src in {"fda", "nmpa"}:
        return f"`{src.upper()}:{eid}`"
    return f"`{src}:{eid}`"


def _render_evidence_inline(evidence: list[dict]) -> str:
    parts = [_evidence_link(ev.get("source", ""), ev.get("id", "")) for ev in evidence or []]
    parts = [p for p in parts if p]
    return f"（{', '.join(parts)}）" if parts else ""


def _build_evidence_appendix(analysis: dict) -> dict | None:
    """根据 analyst 输出构造证据索引 section，未 grounding 的条目加 ⚠ 标记。"""
    if not isinstance(analysis, dict) or not analysis:
        return None

    keys_zh = {
        "competitive_landscape": "竞品格局",
        "key_trends": "关键趋势",
        "opportunities": "机会",
        "risks": "风险",
        "recommendations": "建议",
    }
    keys_en = {
        "competitive_landscape": "Competitive Landscape",
        "key_trends": "Key Trends",
        "opportunities": "Opportunities",
        "risks": "Risks",
        "recommendations": "Recommendations",
    }

    def _bullet(text: str, evidence: list, unverified: bool) -> str:
        marker = "⚠ " if unverified else ""
        cite = _render_evidence_inline(evidence)
        return f"- {marker}{text} {cite}".rstrip()

    zh_parts: list[str] = []
    en_parts: list[str] = []

    def _emit(group_key: str, items: list[dict]) -> None:
        if not items:
            return
        zh_parts.append(f"**{keys_zh[group_key]}**")
        en_parts.append(f"**{keys_en[group_key]}**")
        for it in items:
            if group_key == "competitive_landscape":
                drug = it.get("drug", "")
                stage = it.get("stage", "")
                text_zh = f"{drug}（{stage}）" if stage else drug
                text_en = f"{drug} ({stage})" if stage else drug
                ev = it.get("evidence", [])
                unv = bool(it.get("unverified"))
                zh_parts.append(_bullet(text_zh, ev, unv))
                en_parts.append(_bullet(text_en, ev, unv))
            else:
                text = it.get("text", "")
                if not text:
                    continue
                ev = it.get("evidence", [])
                unv = bool(it.get("unverified"))
                zh_parts.append(_bullet(text, ev, unv))
                en_parts.append(_bullet(text, ev, unv))
        zh_parts.append("")
        en_parts.append("")

    for k in ("competitive_landscape", "key_trends", "opportunities", "risks", "recommendations"):
        _emit(k, analysis.get(k, []) or [])

    unv_count = analysis.get("unverified_count", 0)
    if unv_count:
        zh_parts.insert(0, f"> ⚠ 共 {unv_count} 条结论未匹配到本次检索结果，已标记为未验证。\n")
        en_parts.insert(0, f"> ⚠ {unv_count} finding(s) could not be grounded in retrieved data and are flagged.\n")

    if not zh_parts:
        return None

    return {
        "id": "evidence_appendix",
        "title": SECTION_LABELS["evidence_appendix"],
        "content": {"zh": "\n".join(zh_parts).strip(), "en": "\n".join(en_parts).strip()},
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


def _attach_evidence_appendix(payload: dict, analysis: dict) -> dict:
    """把 evidence_appendix section 追加到 payload，避免和 LLM 生成的内容重叠。"""
    appendix = _build_evidence_appendix(analysis)
    if not appendix:
        return payload
    sections = payload.get("sections") or []
    sections = [s for s in sections if s.get("id") != "evidence_appendix"]
    sections.append(appendix)
    payload["sections"] = sections
    return payload


_ENTITY_TYPE_LABELS = {
    "Drug": {"zh": "药物", "en": "Drug"},
    "Target": {"zh": "靶点", "en": "Target"},
    "Disease": {"zh": "疾病", "en": "Disease"},
    "Company": {"zh": "公司", "en": "Company"},
    "ClinicalTrial": {"zh": "临床试验", "en": "Clinical Trial"},
    "Patent": {"zh": "专利", "en": "Patent"},
    "Publication": {"zh": "文献", "en": "Publication"},
}


def _build_kg_summary(data: dict) -> dict | None:
    """根据 state 抽取的 entities / relations 构造知识图谱摘要 section。

    展示：
    - 按类型分布的实体数量；
    - 按 provenance 数量排序的 top 10 高频实体（每条带支撑证据数）；
    - 关系总数；
    - 指向独立 Knowledge Graph 页面的指针，演示时一句话过渡到交互式视图。
    """
    entities = data.get("entities") or []
    relations = data.get("relations") or []
    if not entities and not relations:
        return None

    # 按类型分桶
    by_type: dict[str, list[dict]] = {}
    for ent in entities:
        etype = ent.get("type") or "Unknown"
        by_type.setdefault(etype, []).append(ent)

    # 按 provenance 数量排序，取 top 10
    def _prov_count(ent: dict) -> int:
        return len(ent.get("provenance") or [])

    top_entities = sorted(entities, key=_prov_count, reverse=True)[:10]

    def _format_zh() -> str:
        lines: list[str] = []
        lines.append(f"共抽取 **{len(entities)} 个实体** / **{len(relations)} 条关系**，写入 Neo4j 知识图谱并附数据血缘。")
        lines.append("")
        # 按类型分布
        if by_type:
            lines.append("**按类型分布**：")
            for etype in sorted(by_type, key=lambda k: -len(by_type[k])):
                label = _ENTITY_TYPE_LABELS.get(etype, {}).get("zh") or etype
                lines.append(f"- {label}：{len(by_type[etype])} 个")
            lines.append("")
        # Top 高频实体
        if top_entities:
            lines.append("**高频实体（按支撑证据数排序）**：")
            for ent in top_entities:
                name = ent.get("name") or "—"
                etype = ent.get("type") or ""
                label = _ENTITY_TYPE_LABELS.get(etype, {}).get("zh") or etype
                cnt = _prov_count(ent)
                cnt_str = f"{cnt} 条证据" if cnt else "无血缘"
                lines.append(f"- {name}（{label}）— {cnt_str}")
            lines.append("")
        lines.append("> 完整交互式图谱及节点详情、可点击血缘链接见 **Knowledge Graph** 页面。")
        return "\n".join(lines).strip()

    def _format_en() -> str:
        lines: list[str] = []
        lines.append(f"Extracted **{len(entities)} entities** / **{len(relations)} relations**, persisted to Neo4j with provenance lineage.")
        lines.append("")
        if by_type:
            lines.append("**Entities by type:**")
            for etype in sorted(by_type, key=lambda k: -len(by_type[k])):
                label = _ENTITY_TYPE_LABELS.get(etype, {}).get("en") or etype
                lines.append(f"- {label}: {len(by_type[etype])}")
            lines.append("")
        if top_entities:
            lines.append("**Top entities by provenance count:**")
            for ent in top_entities:
                name = ent.get("name") or "—"
                etype = ent.get("type") or ""
                label = _ENTITY_TYPE_LABELS.get(etype, {}).get("en") or etype
                cnt = _prov_count(ent)
                cnt_str = (f"{cnt} source" if cnt == 1 else f"{cnt} sources") if cnt else "no provenance"
                lines.append(f"- {name} ({label}) — {cnt_str}")
            lines.append("")
        lines.append("> See the **Knowledge Graph** page for the full interactive graph and clickable provenance links.")
        return "\n".join(lines).strip()

    return {
        "id": "kg_summary",
        "title": SECTION_LABELS["kg_summary"],
        "content": {"zh": _format_zh(), "en": _format_en()},
    }


def _attach_kg_summary(payload: dict, data: dict) -> dict:
    """把 kg_summary section 追加到 payload，紧邻证据索引前面，便于阅读。"""
    kg_section = _build_kg_summary(data)
    if not kg_section:
        return payload
    sections = payload.get("sections") or []
    sections = [s for s in sections if s.get("id") != "kg_summary"]
    # 插在 evidence_appendix 之前；如果没有 evidence_appendix 就追加在最后
    inserted = False
    new_sections: list[dict] = []
    for s in sections:
        if s.get("id") == "evidence_appendix" and not inserted:
            new_sections.append(kg_section)
            inserted = True
        new_sections.append(s)
    if not inserted:
        new_sections.append(kg_section)
    payload["sections"] = new_sections
    return payload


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
    payload = _normalize_payload(payload, query)
    payload = _attach_kg_summary(payload, data)
    return _attach_evidence_appendix(payload, data.get("analysis") or {})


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
    payload = _normalize_payload(payload, query)
    payload = _attach_kg_summary(payload, data)
    return _attach_evidence_appendix(payload, data.get("analysis") or {})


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

    # GLP-1 类药物雷达图：早期 demo 留下的静态对比数据，只在 query 与 GLP-1
    # 真的相关时才渲染，避免在 TNF-a / EGFR 等其它适应症的报告里出现误导性的
    # "种子药物对比"。维度（HbA1c / 减重 / CV 获益…）也只对 GLP-1 / 糖尿病有意义。
    if _is_glp1_query(data):
        charts.append(
            {
                "type": "radar",
                "title": {
                    "zh": "GLP-1 类药物对比（示例数据，非来自本次检索）",
                    "en": "GLP-1 Drug Comparison (illustrative seed data, not from this query)",
                },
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


_GLP1_KEYWORDS = {
    "glp", "glp-1", "glp1", "glp-1r", "glp1r", "gipr", "gip",
    "semaglutide", "tirzepatide", "liraglutide", "dulaglutide",
    "ozempic", "wegovy", "mounjaro", "trulicity", "victoza", "saxenda",
    "司美格鲁肽", "替尔泊肽", "利拉鲁肽", "度拉糖肽",
}


def _is_glp1_query(data: dict) -> bool:
    """判断当前 query / 抽取的药名 / 靶点是否真的属于 GLP-1 范畴。

    用关键字白名单做朴素匹配；命中即认为可以展示 GLP-1 雷达对比，否则跳过，
    避免给 TNF-a / EGFR 等无关 query 渲染误导性的"种子药物对比"。
    """
    haystack_parts: list[str] = [str(data.get("query") or "")]
    haystack_parts.extend(str(name) for name in data.get("drug_names") or [])
    haystack_parts.extend(str(t) for t in data.get("targets") or [])
    haystack = " ".join(haystack_parts).lower()
    return any(kw in haystack for kw in _GLP1_KEYWORDS)
