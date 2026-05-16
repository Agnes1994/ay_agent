"""Entity and relationship extraction from biomedical text using Claude.

每个抽取出的 entity / relation 都会附带 ``provenance`` 字段（``list[str]``），
格式 ``"<source>:<id>"`` —— 例如 ``"pubmed:12345"`` 或 ``"trial:NCT00012345"``。
这是数据血缘追踪的核心字段，会被 ``kg_builder`` 节点透传到 Neo4j。
"""

import json

from services.llm import generate_text

EXTRACTION_PROMPT = """You are a biomedical entity extraction system. From the given text, extract entities and relationships relevant to drug discovery and competitive analysis.

## Entity Types
- Drug: drug names (generic or brand)
- Target: molecular targets (receptors, enzymes, genes)
- Disease: diseases, conditions, indications
- Company: pharmaceutical companies
- ClinicalTrial: clinical trial identifiers (NCT numbers)

## Relationship Types
- TARGETS: Drug -> Target
- TREATS: Drug -> Disease
- DEVELOPED_BY: Drug -> Company
- TESTED_IN: Drug -> ClinicalTrial
- ASSOCIATED_WITH: Target -> Disease

## Output Format
Return a JSON object with exactly this structure:
{
  "entities": [
    {"name": "entity name", "type": "Drug|Target|Disease|Company|ClinicalTrial", "properties": {}}
  ],
  "relations": [
    {"source": "source entity name", "target": "target entity name", "relation_type": "RELATION_TYPE", "properties": {}}
  ]
}

Only extract entities and relationships that are explicitly stated or strongly implied in the text. Be precise with entity names - use standard scientific nomenclature."""


def _merge_provenance(existing: list[str] | None, incoming: list[str]) -> list[str]:
    """合并两个 provenance 列表并去重，保持插入顺序。"""
    out: list[str] = []
    seen: set[str] = set()
    for src in (existing or []) + incoming:
        if src and src not in seen:
            seen.add(src)
            out.append(src)
    return out


async def extract_entities(text: str, context: str = "") -> dict:
    """
    Extract biomedical entities and relationships from text.

    Args:
        text: The text to extract from (e.g., abstract, trial description)
        context: Optional context about what kind of text this is

    Returns:
        {"entities": [...], "relations": [...]}
    """
    user_message = "Extract entities and relationships from the following biomedical text."
    if context:
        user_message += f"\nContext: {context}"
    user_message += f"\n\nText:\n{text}"

    content = await generate_text(
        max_tokens=2000,
        system=EXTRACTION_PROMPT,
        user=user_message,
    )

    # Extract JSON from response (handle markdown code blocks)
    if "```json" in content:
        content = content.split("```json")[1].split("```")[0]
    elif "```" in content:
        content = content.split("```")[1].split("```")[0]

    try:
        result = json.loads(content.strip())
    except json.JSONDecodeError:
        result = {"entities": [], "relations": []}

    return result


async def extract_from_pubmed_results(articles: list[dict]) -> dict:
    """Extract entities from a batch of PubMed articles，并为每条结果附带 ``pubmed:PMID`` 血缘。"""
    entities_by_key: dict[tuple, dict] = {}
    all_relations: list[dict] = []

    for article in articles[:10]:  # Limit to avoid excessive API calls
        if not article.get("abstract"):
            continue
        pmid = str(article.get("pmid") or "").strip()
        source_tag = f"pubmed:{pmid}" if pmid else "pubmed:unknown"
        text = f"Title: {article.get('title', '')}\nAbstract: {article.get('abstract', '')}"

        result = await extract_entities(text, context="PubMed article abstract")

        for entity in result.get("entities", []):
            key = (entity["name"].lower(), entity["type"])
            if key in entities_by_key:
                existing = entities_by_key[key]
                existing["provenance"] = _merge_provenance(existing.get("provenance"), [source_tag])
            else:
                entity["provenance"] = [source_tag]
                entities_by_key[key] = entity

        for rel in result.get("relations", []):
            rel["provenance"] = _merge_provenance(rel.get("provenance"), [source_tag])
            all_relations.append(rel)

    return {"entities": list(entities_by_key.values()), "relations": all_relations}


async def extract_from_clinical_trials(trials: list[dict]) -> dict:
    """Extract entities from clinical trial data，并为每条结果附带 ``trial:NCT`` 血缘。"""
    entities_by_key: dict[tuple, dict] = {}
    all_relations: list[dict] = []

    for trial in trials[:15]:
        nct_id = str(trial.get("nct_id") or "").strip()
        source_tag = f"trial:{nct_id}" if nct_id else "trial:unknown"
        text = (
            f"Title: {trial.get('title', '')}\n"
            f"Sponsor: {trial.get('sponsor', '')}\n"
            f"Phase: {trial.get('phase', '')}\n"
            f"Conditions: {', '.join(trial.get('conditions', []))}\n"
            f"Summary: {trial.get('summary', '')}"
        )

        result = await extract_entities(text, context="ClinicalTrials.gov study record")

        for entity in result.get("entities", []):
            key = (entity["name"].lower(), entity["type"])
            if key in entities_by_key:
                existing = entities_by_key[key]
                existing["provenance"] = _merge_provenance(existing.get("provenance"), [source_tag])
            else:
                entity["provenance"] = [source_tag]
                entities_by_key[key] = entity

        # Also add the trial itself as an entity
        if nct_id:
            trial_key = (nct_id.lower(), "ClinicalTrial")
            if trial_key in entities_by_key:
                existing = entities_by_key[trial_key]
                existing["provenance"] = _merge_provenance(existing.get("provenance"), [source_tag])
            else:
                entities_by_key[trial_key] = {
                    "name": nct_id,
                    "type": "ClinicalTrial",
                    "properties": {
                        "title": trial.get("title", ""),
                        "phase": trial.get("phase", ""),
                        "status": trial.get("status", ""),
                    },
                    "provenance": [source_tag],
                }

        for rel in result.get("relations", []):
            rel["provenance"] = _merge_provenance(rel.get("provenance"), [source_tag])
            all_relations.append(rel)

    return {"entities": list(entities_by_key.values()), "relations": all_relations}
