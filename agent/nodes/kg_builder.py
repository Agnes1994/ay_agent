"""Knowledge Graph builder node - extracts entities and writes to Neo4j."""

from agent.state import AgentState
from services import entity_extraction, knowledge_graph as kg


async def run(state: AgentState) -> dict:
    """Extract entities from search results and build the knowledge graph."""
    entities = []
    relations = []

    # Extract from PubMed results
    pubmed_results = state.get("pubmed_results", [])
    if pubmed_results:
        try:
            lit_extraction = await entity_extraction.extract_from_pubmed_results(pubmed_results)
            entities.extend(lit_extraction.get("entities", []))
            relations.extend(lit_extraction.get("relations", []))
        except Exception:
            pass

    # Extract from clinical trials
    trials = state.get("clinical_trials", [])
    if trials:
        try:
            trial_extraction = await entity_extraction.extract_from_clinical_trials(trials)
            entities.extend(trial_extraction.get("entities", []))
            relations.extend(trial_extraction.get("relations", []))
        except Exception:
            pass

    # Write to Neo4j
    try:
        for entity in entities:
            _upsert_entity(entity)
        for rel in relations:
            _upsert_relation(rel)
    except Exception:
        pass  # Neo4j may not be available in all environments

    # Also add publications to the graph
    for article in pubmed_results[:20]:
        try:
            kg.upsert_publication({
                "pmid": article.get("pmid", ""),
                "title": article.get("title", ""),
                "journal": article.get("journal", ""),
                "date": article.get("date", ""),
            })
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
