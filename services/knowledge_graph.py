"""Neo4j knowledge graph service for biomedical entity storage and querying."""

from contextlib import contextmanager

from neo4j import GraphDatabase

from config.settings import settings

_driver = None


def get_driver():
    global _driver
    if _driver is None:
        _driver = GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
        )
    return _driver


def close():
    global _driver
    if _driver:
        _driver.close()
        _driver = None


@contextmanager
def session():
    driver = get_driver()
    s = driver.session()
    try:
        yield s
    finally:
        s.close()


# --- Schema initialization ---

def init_schema():
    """Create constraints and indexes for the knowledge graph."""
    constraints = [
        "CREATE CONSTRAINT IF NOT EXISTS FOR (d:Drug) REQUIRE d.name IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (t:Target) REQUIRE t.name IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (dis:Disease) REQUIRE dis.name IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (c:Company) REQUIRE c.name IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (ct:ClinicalTrial) REQUIRE ct.nct_id IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (p:Patent) REQUIRE p.patent_id IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (pub:Publication) REQUIRE pub.pmid IS UNIQUE",
    ]
    with session() as s:
        for cypher in constraints:
            s.run(cypher)


# --- Entity upsert ---

def upsert_drug(drug: dict) -> None:
    cypher = """
    MERGE (d:Drug {name: $name})
    SET d += $props
    """
    props = {k: v for k, v in drug.items() if k != "name" and not isinstance(v, (list, dict))}
    with session() as s:
        s.run(cypher, name=drug["name"], props=props)


def upsert_target(target: dict) -> None:
    cypher = """
    MERGE (t:Target {name: $name})
    SET t += $props
    """
    props = {k: v for k, v in target.items() if k != "name" and not isinstance(v, (list, dict))}
    with session() as s:
        s.run(cypher, name=target["name"], props=props)


def upsert_disease(disease: dict) -> None:
    cypher = """
    MERGE (dis:Disease {name: $name})
    SET dis += $props
    """
    props = {k: v for k, v in disease.items() if k != "name" and not isinstance(v, (list, dict))}
    with session() as s:
        s.run(cypher, name=disease["name"], props=props)


def upsert_company(company: dict) -> None:
    cypher = """
    MERGE (c:Company {name: $name})
    SET c += $props
    """
    props = {k: v for k, v in company.items() if k != "name" and not isinstance(v, (list, dict))}
    with session() as s:
        s.run(cypher, name=company["name"], props=props)


def upsert_clinical_trial(trial: dict) -> None:
    cypher = """
    MERGE (ct:ClinicalTrial {nct_id: $nct_id})
    SET ct += $props
    """
    props = {k: v for k, v in trial.items() if k != "nct_id" and not isinstance(v, (list, dict))}
    with session() as s:
        s.run(cypher, nct_id=trial["nct_id"], props=props)


def upsert_patent(patent: dict) -> None:
    cypher = """
    MERGE (p:Patent {patent_id: $patent_id})
    SET p += $props
    """
    props = {k: v for k, v in patent.items() if k != "patent_id" and not isinstance(v, (list, dict))}
    with session() as s:
        s.run(cypher, patent_id=patent["patent_id"], props=props)


def upsert_publication(pub: dict) -> None:
    cypher = """
    MERGE (pub:Publication {pmid: $pmid})
    SET pub += $props
    """
    props = {k: v for k, v in pub.items() if k != "pmid" and not isinstance(v, (list, dict))}
    with session() as s:
        s.run(cypher, pmid=pub["pmid"], props=props)


# --- Relationship creation ---

def create_relationship(
    from_label: str,
    from_key: str,
    from_value: str,
    rel_type: str,
    to_label: str,
    to_key: str,
    to_value: str,
    properties: dict | None = None,
) -> None:
    """Create a relationship between two nodes."""
    props_clause = ""
    params = {"from_val": from_value, "to_val": to_value}
    if properties:
        props_clause = " SET r += $props"
        params["props"] = properties

    cypher = f"""
    MATCH (a:{from_label} {{{from_key}: $from_val}})
    MATCH (b:{to_label} {{{to_key}: $to_val}})
    MERGE (a)-[r:{rel_type}]->(b)
    {props_clause}
    """
    with session() as s:
        s.run(cypher, **params)


# --- Query helpers ---

def run_cypher(cypher: str, params: dict | None = None) -> list[dict]:
    """Run arbitrary Cypher query and return results as list of dicts."""
    with session() as s:
        result = s.run(cypher, **(params or {}))
        return [dict(record) for record in result]


def get_drug_network(drug_name: str) -> dict:
    """Get all entities and relationships connected to a drug."""
    cypher = """
    MATCH (d:Drug {name: $name})-[r]-(n)
    RETURN d, type(r) as rel_type, labels(n)[0] as node_type, properties(n) as node_props
    """
    records = run_cypher(cypher, {"name": drug_name})

    nodes = [{"name": drug_name, "type": "Drug"}]
    edges = []
    seen = set()

    for rec in records:
        node_name = rec["node_props"].get("name", rec["node_props"].get("nct_id", rec["node_props"].get("pmid", "")))
        if node_name and node_name not in seen:
            nodes.append({"name": str(node_name), "type": rec["node_type"], **rec["node_props"]})
            seen.add(node_name)
        edges.append({
            "source": drug_name,
            "target": str(node_name),
            "relation": rec["rel_type"],
        })

    return {"nodes": nodes, "edges": edges}


def get_graph_stats() -> dict:
    """Get basic statistics about the knowledge graph."""
    stats = {}
    for label in ["Drug", "Target", "Disease", "Company", "ClinicalTrial", "Patent", "Publication"]:
        result = run_cypher(f"MATCH (n:{label}) RETURN count(n) as cnt")
        stats[label] = result[0]["cnt"] if result else 0

    rel_result = run_cypher("MATCH ()-[r]->() RETURN count(r) as cnt")
    stats["total_relationships"] = rel_result[0]["cnt"] if rel_result else 0

    return stats


def get_full_graph(limit: int = 200) -> dict:
    """Get full graph data for visualization."""
    cypher = """
    MATCH (n)-[r]->(m)
    RETURN labels(n)[0] as source_type, properties(n) as source_props,
           type(r) as rel_type,
           labels(m)[0] as target_type, properties(m) as target_props
    LIMIT $limit
    """
    records = run_cypher(cypher, {"limit": limit})

    nodes = {}
    edges = []

    for rec in records:
        src_name = _node_name(rec["source_props"], rec["source_type"])
        tgt_name = _node_name(rec["target_props"], rec["target_type"])

        if src_name not in nodes:
            nodes[src_name] = {"name": src_name, "type": rec["source_type"]}
        if tgt_name not in nodes:
            nodes[tgt_name] = {"name": tgt_name, "type": rec["target_type"]}

        edges.append({
            "source": src_name,
            "target": tgt_name,
            "relation": rec["rel_type"],
        })

    return {"nodes": list(nodes.values()), "edges": edges}


def _node_name(props: dict, label: str) -> str:
    for key in ["name", "nct_id", "patent_id", "pmid"]:
        if key in props:
            return str(props[key])
    return f"{label}_{id(props)}"


# --- Seed data loading ---

def load_seed_data():
    """Load GLP-1 seed data into the knowledge graph."""
    import json
    from pathlib import Path

    # Load drugs
    drugs_path = Path("data/seed/glp1_drugs.json")
    if drugs_path.exists():
        with open(drugs_path, "r", encoding="utf-8") as f:
            drugs = json.load(f)
        for drug in drugs:
            upsert_drug({"name": drug["generic_name"], "mechanism": drug["mechanism"], "route": ", ".join(drug.get("route", [])), "status": drug["status"], "phase": drug["phase"]})
            # Company
            upsert_company({"name": drug["company"]})
            create_relationship("Drug", "name", drug["generic_name"], "DEVELOPED_BY", "Company", "name", drug["company"])
            # Targets
            for target_name in drug.get("targets", []):
                upsert_target({"name": target_name})
                create_relationship("Drug", "name", drug["generic_name"], "TARGETS", "Target", "name", target_name)
            # Indications
            for indication in drug.get("indications", []):
                upsert_disease({"name": indication})
                create_relationship("Drug", "name", drug["generic_name"], "TREATS", "Disease", "name", indication)

    # Load targets with disease associations
    targets_path = Path("data/seed/glp1_targets.json")
    if targets_path.exists():
        with open(targets_path, "r", encoding="utf-8") as f:
            targets = json.load(f)
        for target in targets:
            upsert_target({
                "name": target["name"],
                "full_name": target.get("full_name", ""),
                "gene_symbol": target.get("gene_symbol", ""),
                "uniprot_id": target.get("uniprot_id", ""),
                "type": target.get("type", ""),
            })
            for disease in target.get("associated_diseases", []):
                upsert_disease({"name": disease["name"], "mesh_id": disease.get("mesh_id", "")})
                create_relationship("Target", "name", target["name"], "ASSOCIATED_WITH", "Disease", "name", disease["name"], {"evidence_level": disease.get("evidence_level", "")})

    # Load patents
    patents_path = Path("data/seed/glp1_patents.json")
    if patents_path.exists():
        with open(patents_path, "r", encoding="utf-8") as f:
            patents = json.load(f)
        for patent in patents:
            upsert_patent({
                "patent_id": patent["patent_id"],
                "title": patent.get("title", ""),
                "assignee": patent.get("assignee", ""),
                "filing_date": patent.get("filing_date", ""),
                "expiry_estimate": patent.get("expiry_estimate", ""),
            })
            drug_name = patent.get("drug", "")
            if drug_name:
                # Try to match to existing drug
                create_relationship("Drug", "name", drug_name, "PROTECTED_BY", "Patent", "patent_id", patent["patent_id"])
