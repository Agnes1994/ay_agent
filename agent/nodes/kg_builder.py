"""Knowledge Graph builder node - extracts entities and writes to Neo4j.

每条 entity / relation 都会带 ``provenance`` 字段（``list[str]``，形如
``["pubmed:12345", "trial:NCT00012345"]``），在写入 Neo4j 时与已有 provenance
合并去重，从而实现数据血缘追踪。
"""

import asyncio

from agent.nodes._base import node_safe
from agent.state import AgentState
from services import entity_extraction, knowledge_graph as kg


@node_safe("kg_builder", defaults={"entities": [], "relations": []})
async def run(state: AgentState) -> dict:
    """Extract entities from search results and build the knowledge graph."""
    entities = []
    relations = []

    # Extract from PubMed results (with timeout)
    pubmed_results = state.get("pubmed_results", [])
    if pubmed_results:
        try:
            lit_extraction = await asyncio.wait_for(
                entity_extraction.extract_from_pubmed_results(pubmed_results),
                timeout=30,
            )
            entities.extend(lit_extraction.get("entities", []))
            relations.extend(lit_extraction.get("relations", []))
        except Exception:
            pass

    # Extract from clinical trials (with timeout)
    trials = state.get("clinical_trials", [])
    if trials:
        try:
            trial_extraction = await asyncio.wait_for(
                entity_extraction.extract_from_clinical_trials(trials),
                timeout=30,
            )
            entities.extend(trial_extraction.get("entities", []))
            relations.extend(trial_extraction.get("relations", []))
        except Exception:
            pass

    # Write to Neo4j (non-blocking)
    try:
        for entity in entities:
            _upsert_entity(entity)
        for rel in relations:
            _upsert_relation(rel)
    except Exception:
        pass

    return {"entities": entities, "relations": relations}


def _upsert_entity(entity: dict) -> None:
    """Upsert an entity to Neo4j based on its type，并带上 provenance。"""
    name = entity.get("name", "")
    etype = entity.get("type", "")
    props = entity.get("properties", {})
    provenance = entity.get("provenance", []) or []

    if not name:
        return

    try:
        if etype == "Drug":
            kg.upsert_drug({"name": name, **props}, provenance=provenance)
        elif etype == "Target":
            kg.upsert_target({"name": name, **props}, provenance=provenance)
        elif etype == "Disease":
            kg.upsert_disease({"name": name, **props}, provenance=provenance)
        elif etype == "Company":
            kg.upsert_company({"name": name, **props}, provenance=provenance)
        elif etype == "ClinicalTrial":
            kg.upsert_clinical_trial({"nct_id": name, **props}, provenance=provenance)
    except Exception:
        pass


def _upsert_relation(rel: dict) -> None:
    """Create a relationship in Neo4j，并带上 provenance。"""
    source = rel.get("source", "")
    target = rel.get("target", "")
    rel_type = rel.get("relation_type", "")
    provenance = rel.get("provenance", []) or []

    if not (source and target and rel_type):
        return

    # Map relation types to node labels and keys
    rel_mapping = {
        "TARGETS": ("Drug", "name", "Target", "name"),
        "TREATS": ("Drug", "name", "Disease", "name"),
        "DEVELOPED_BY": ("Drug", "name", "Company", "name"),
        "TESTED_IN": ("Drug", "name", "ClinicalTrial", "nct_id"),
        "ASSOCIATED_WITH": ("Target", "name", "Disease", "name"),
        "MENTIONED_IN": ("Drug", "name", "Publication", "pmid"),
    }

    mapping = rel_mapping.get(rel_type)
    if not mapping:
        return

    from_label, from_key, to_label, to_key = mapping
    try:
        kg.create_relationship(
            from_label, from_key, source,
            rel_type,
            to_label, to_key, target,
            rel.get("properties"),
            provenance=provenance,
        )
    except Exception:
        pass
