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


# --- Provenance helpers ---

def _clean_provenance(provenance: list[str] | None) -> list[str]:
    """规范化 provenance 列表：去空、去重、保持顺序。

    格式约定：每个元素形如 ``"<source>:<id>"``，例如 ``"pubmed:12345"``、
    ``"trial:NCT00012345"``、``"patent:US1234567A1"``、``"fda:..."``、``"nmpa:..."``。
    """
    if not provenance:
        return []
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in provenance:
        if not item or not isinstance(item, str):
            continue
        item = item.strip()
        if item and item not in seen:
            seen.add(item)
            cleaned.append(item)
    return cleaned


def _merge_provenance_cypher(var: str) -> str:
    """生成把 ``$provenance`` 与节点已有 provenance 合并去重的 Cypher 片段。

    使用纯 Cypher 不依赖 APOC，保证在 Neo4j Community 默认部署下也能工作。
    """
    return (
        f"WITH {var}, coalesce({var}.provenance, []) + $provenance AS combined "
        f"WITH {var}, reduce(acc = [], x IN combined | "
        f"  CASE WHEN x IS NULL OR x IN acc THEN acc ELSE acc + x END) AS deduped "
        f"SET {var}.provenance = deduped"
    )


# --- Entity upsert ---

def _upsert_node(
    label: str,
    key_field: str,
    key_value: str,
    props: dict,
    provenance: list[str] | None = None,
) -> None:
    """通用节点 upsert：MERGE 节点 + 合并属性 + 合并 provenance。"""
    if not key_value:
        return
    flat_props = {
        k: v for k, v in props.items()
        if k not in (key_field, "provenance") and not isinstance(v, (list, dict))
    }
    prov = _clean_provenance(provenance)
    cypher = (
        f"MERGE (n:{label} {{{key_field}: $key_value}}) "
        f"SET n += $props "
        f"{_merge_provenance_cypher('n')}"
    )
    with session() as s:
        s.run(cypher, key_value=key_value, props=flat_props, provenance=prov)


def upsert_drug(drug: dict, provenance: list[str] | None = None) -> None:
    _upsert_node("Drug", "name", drug.get("name", ""), drug, provenance)


def upsert_target(target: dict, provenance: list[str] | None = None) -> None:
    _upsert_node("Target", "name", target.get("name", ""), target, provenance)


def upsert_disease(disease: dict, provenance: list[str] | None = None) -> None:
    _upsert_node("Disease", "name", disease.get("name", ""), disease, provenance)


def upsert_company(company: dict, provenance: list[str] | None = None) -> None:
    _upsert_node("Company", "name", company.get("name", ""), company, provenance)


def upsert_clinical_trial(trial: dict, provenance: list[str] | None = None) -> None:
    _upsert_node("ClinicalTrial", "nct_id", trial.get("nct_id", ""), trial, provenance)


def upsert_patent(patent: dict, provenance: list[str] | None = None) -> None:
    _upsert_node("Patent", "patent_id", patent.get("patent_id", ""), patent, provenance)


def upsert_publication(pub: dict, provenance: list[str] | None = None) -> None:
    _upsert_node("Publication", "pmid", pub.get("pmid", ""), pub, provenance)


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
    provenance: list[str] | None = None,
) -> None:
    """Create a relationship between two nodes，同时合并 provenance。"""
    params = {"from_val": from_value, "to_val": to_value, "provenance": _clean_provenance(provenance)}
    set_clauses = [_merge_provenance_cypher("r")]
    if properties:
        set_clauses.insert(0, "SET r += $props")
        params["props"] = properties

    cypher = (
        f"MATCH (a:{from_label} {{{from_key}: $from_val}}) "
        f"MATCH (b:{to_label} {{{to_key}: $to_val}}) "
        f"MERGE (a)-[r:{rel_type}]->(b) "
        + " ".join(set_clauses)
    )
    with session() as s:
        s.run(cypher, **params)


# --- Query helpers ---

def run_cypher(cypher: str, params: dict | None = None) -> list[dict]:
    """Run arbitrary Cypher query and return results as list of dicts."""
    with session() as s:
        result = s.run(cypher, **(params or {}))
        return [dict(record) for record in result]


def get_node_provenance(label: str, key_field: str, key_value: str) -> list[str]:
    """读取单个节点的 provenance 列表（已去重）。

    Args:
        label: 节点 label，如 "Drug"
        key_field: 主键字段名，如 "name" / "nct_id"
        key_value: 主键值
    """
    cypher = (
        f"MATCH (n:{label} {{{key_field}: $key_value}}) "
        f"RETURN coalesce(n.provenance, []) AS provenance"
    )
    records = run_cypher(cypher, {"key_value": key_value})
    if not records:
        return []
    return _clean_provenance(records[0].get("provenance", []))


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
            nodes[src_name] = {
                "name": src_name,
                "type": rec["source_type"],
                "provenance": _clean_provenance(rec["source_props"].get("provenance")),
            }
        if tgt_name not in nodes:
            nodes[tgt_name] = {
                "name": tgt_name,
                "type": rec["target_type"],
                "provenance": _clean_provenance(rec["target_props"].get("provenance")),
            }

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

    seed_provenance = ["seed:glp1_demo"]

    # Load drugs
    drugs_path = Path("data/seed/glp1_drugs.json")
    if drugs_path.exists():
        with open(drugs_path, "r", encoding="utf-8") as f:
            drugs = json.load(f)
        for drug in drugs:
            upsert_drug(
                {"name": drug["generic_name"], "mechanism": drug["mechanism"], "route": ", ".join(drug.get("route", [])), "status": drug["status"], "phase": drug["phase"]},
                provenance=seed_provenance,
            )
            # Company
            upsert_company({"name": drug["company"]}, provenance=seed_provenance)
            create_relationship("Drug", "name", drug["generic_name"], "DEVELOPED_BY", "Company", "name", drug["company"], provenance=seed_provenance)
            # Targets
            for target_name in drug.get("targets", []):
                upsert_target({"name": target_name}, provenance=seed_provenance)
                create_relationship("Drug", "name", drug["generic_name"], "TARGETS", "Target", "name", target_name, provenance=seed_provenance)
            # Indications
            for indication in drug.get("indications", []):
                upsert_disease({"name": indication}, provenance=seed_provenance)
                create_relationship("Drug", "name", drug["generic_name"], "TREATS", "Disease", "name", indication, provenance=seed_provenance)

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
            }, provenance=seed_provenance)
            for disease in target.get("associated_diseases", []):
                upsert_disease({"name": disease["name"], "mesh_id": disease.get("mesh_id", "")}, provenance=seed_provenance)
                create_relationship("Target", "name", target["name"], "ASSOCIATED_WITH", "Disease", "name", disease["name"], {"evidence_level": disease.get("evidence_level", "")}, provenance=seed_provenance)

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
            }, provenance=seed_provenance)
            drug_name = patent.get("drug", "")
            if drug_name:
                # Try to match to existing drug
                create_relationship("Drug", "name", drug_name, "PROTECTED_BY", "Patent", "patent_id", patent["patent_id"], provenance=seed_provenance)
