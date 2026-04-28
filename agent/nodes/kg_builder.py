"""Knowledge Graph builder node - extracts entities and writes to Neo4j."""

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
    """Upsert an entity to Neo4j based on its type."""
    name = entity.get("name", "")
    etype = entity.get("type", "")
    props = entity.get("properties", {})

    if not name:
        return

    try:
        if etype == "Drug":
            kg.upsert_drug({"name": name, **props})
        elif etype == "Target":
            kg.upsert_target({"name": name, **props})
        elif etype == "Disease":
            kg.upsert_disease({"name": name, **props})
        elif etype == "Company":
            kg.upsert_company({"name": name, **props})
        elif etype == "ClinicalTrial":
            kg.upsert_clinical_trial({"nct_id": name, **props})
    except Exception:
        pass


def _upsert_relation(rel: dict) -> None:
    """Create a relationship in Neo4j."""
    source = rel.get("source", "")
    target = rel.get("target", "")
    rel_type = rel.get("relation_type", "")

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
        )
    except Exception:
        pass
