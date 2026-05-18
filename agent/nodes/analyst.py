"""Analyst node - performs competitive analysis on aggregated data."""

from agent.nodes._base import node_safe
from agent.prompts.analyst import ANALYST_SYSTEM_PROMPT
from agent.state import AgentState
from services.llm import generate_json

EVIDENCE_LIST_KEYS = ("key_trends", "opportunities", "risks", "recommendations")


def _collect_known_ids(state: AgentState) -> dict[str, set[str]]:
    """从 state 抽取每种数据源的合法 ID 集合，用于校验 LLM 引用。"""
    return {
        "trial": {t.get("nct_id", "") for t in state.get("clinical_trials", []) if t.get("nct_id")},
        "pubmed": {str(a.get("pmid", "")) for a in state.get("pubmed_results", []) if a.get("pmid")},
        "patent": {p.get("patent_id", "") for p in state.get("patent_results", []) if p.get("patent_id")},
        "fda": {f.get("drug_name", "").lower() for f in state.get("fda_approvals", []) if f.get("drug_name")},
        "nmpa": {n.get("drug_name", "").lower() for n in state.get("nmpa_approvals", []) if n.get("drug_name")},
    }


def _verify_evidence(evidence: list, known_ids: dict[str, set[str]]) -> tuple[list, bool]:
    """逐条校验 evidence；返回 (标注过的 evidence, 是否至少有一条命中)。"""
    if not isinstance(evidence, list):
        return [], False
    cleaned = []
    grounded = False
    for ev in evidence:
        if not isinstance(ev, dict):
            continue
        src = (ev.get("source") or "").lower()
        eid = str(ev.get("id") or "").strip()
        if not src or not eid:
            continue
        ids = known_ids.get(src, set())
        verified = eid in ids or eid.lower() in ids
        if verified:
            grounded = True
        cleaned.append({"source": src, "id": eid, "verified": verified})
    return cleaned, grounded


def _annotate_finding(item, known_ids: dict[str, set[str]]) -> dict | None:
    """统一把 finding 标准化为 {text, evidence, unverified}。"""
    if isinstance(item, str):
        return {"text": item, "evidence": [], "unverified": True}
    if not isinstance(item, dict):
        return None
    text = item.get("text") or item.get("description") or ""
    evidence, grounded = _verify_evidence(item.get("evidence", []), known_ids)
    if not text:
        return None
    return {"text": text, "evidence": evidence, "unverified": not grounded}


def _annotate_landscape(items, known_ids: dict[str, set[str]]) -> list[dict]:
    out = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        evidence, grounded = _verify_evidence(item.get("evidence", []), known_ids)
        annotated = {**item, "evidence": evidence, "unverified": not grounded}
        out.append(annotated)
    return out


@node_safe("analyst", defaults={"analysis": {}})
async def run(state: AgentState) -> dict:
    """跑竞品分析；强制要求 LLM 输出带 evidence 的 JSON，并对引用做 grounding 校验。"""
    context = _build_context(state)
    query = state.get("query", "the queried drug/target")

    parsed = await generate_json(
        system=ANALYST_SYSTEM_PROMPT,
        user=f"Analyze the following competitive data for: {query}\n\n{context}",
        # 实测 semaglutide 这类丰富 query 会产出 14k+ 字符的双语 + 多 finding JSON，
        # 4000 tokens 会被截断；8000 给足空间，按 Sonnet $15/MTok 单次约 $0.12，可接受。
        max_tokens=8000,
        label="analyst",
    )

    if not isinstance(parsed, dict):
        return {
            "analysis": {
                "summary": "分析阶段未能从 LLM 拿到结构化结果，已回退为空分析。",
                "competitive_landscape": [],
                "key_trends": [],
                "opportunities": [],
                "risks": [],
                "recommendations": [],
            },
            "errors": ["[analyst] LLM 未返回可解析 JSON"],
        }

    known_ids = _collect_known_ids(state)
    analysis = {
        "summary": parsed.get("summary", "") if isinstance(parsed.get("summary"), str) else "",
        "competitive_landscape": _annotate_landscape(parsed.get("competitive_landscape", []), known_ids),
    }
    for key in EVIDENCE_LIST_KEYS:
        annotated = []
        for raw in parsed.get(key, []) or []:
            f = _annotate_finding(raw, known_ids)
            if f:
                annotated.append(f)
        analysis[key] = annotated

    # 统计未 grounding 的条目数，便于上层观察
    unverified_total = sum(
        1
        for key in EVIDENCE_LIST_KEYS
        for f in analysis[key]
        if f.get("unverified")
    ) + sum(1 for c in analysis["competitive_landscape"] if c.get("unverified"))
    analysis["unverified_count"] = unverified_total

    return {"analysis": analysis}


def _build_context(state: AgentState) -> str:
    parts = []

    # Literature
    articles = state.get("pubmed_results", [])
    if articles:
        parts.append(f"## PubMed Literature ({len(articles)} articles)")
        for a in articles[:8]:
            parts.append(f"- {a.get('title', '')} (PMID: {a.get('pmid', '')})")

    # Trials
    trials = state.get("clinical_trials", [])
    if trials:
        parts.append(f"\n## Clinical Trials ({len(trials)} studies)")
        for t in trials[:15]:
            parts.append(
                f"- {t.get('nct_id', '')}: {t.get('title', '')} | "
                f"{t.get('phase', '')} | {t.get('status', '')} | {t.get('sponsor', '')}"
            )

    # Patents
    patents = state.get("patent_results", [])
    if patents:
        parts.append(f"\n## Patents ({len(patents)} patents)")
        for p in patents:
            parts.append(f"- {p.get('patent_id', '')}: {p.get('title', '')} | Expiry: {p.get('expiry_estimate', '')}")

    # Regulatory
    fda = state.get("fda_approvals", [])
    nmpa = state.get("nmpa_approvals", [])
    if fda or nmpa:
        parts.append(f"\n## Regulatory (FDA: {len(fda)}, NMPA: {len(nmpa)})")
        for f_ in fda[:5]:
            parts.append(f"- FDA: {f_.get('drug_name', '')} | {f_.get('approval_date', '')}")
        for n in nmpa[:5]:
            parts.append(f"- NMPA: {n.get('drug_name', '')} | {n.get('approval_date', '')}")

    # KG entities
    entities = state.get("entities", [])
    if entities:
        parts.append(f"\n## Extracted Entities ({len(entities)})")
        entity_types = {}
        for e in entities:
            t = e.get("type", "Unknown")
            entity_types.setdefault(t, []).append(e.get("name", ""))
        for t, names in entity_types.items():
            parts.append(f"- {t}: {', '.join(names[:10])}")

    return "\n".join(parts) if parts else "No data available for analysis."
