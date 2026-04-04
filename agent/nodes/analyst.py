"""Analyst node - performs competitive analysis on aggregated data."""

import json

import anthropic

from agent.prompts.analyst import ANALYST_SYSTEM_PROMPT
from agent.state import AgentState
from config.settings import settings


async def run(state: AgentState) -> dict:
    """Analyze aggregated data and generate competitive insights."""
    # Build context from all data sources
    context = _build_context(state)

    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    response = await client.messages.create(
        model=settings.claude_model,
        max_tokens=3000,
        system=ANALYST_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": f"Analyze the following GLP-1 competitive data:\n\n{context}",
            }
        ],
    )

    content = response.content[0].text

    # Parse JSON
    if "```json" in content:
        content = content.split("```json")[1].split("```")[0]
    elif "```" in content:
        content = content.split("```")[1].split("```")[0]

    try:
        analysis = json.loads(content.strip())
    except json.JSONDecodeError:
        analysis = {"summary": content, "competitive_landscape": [], "key_trends": [], "opportunities": [], "risks": [], "recommendations": []}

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
