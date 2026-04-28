"""Target knowledge base - SQLite-backed store for biological targets and drug-target mappings."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

_DB_PATH = Path("data/target_kb.db")
_conn: sqlite3.Connection | None = None

TARGET_ALIASES = {
    "glp-1": "GLP-1R",
    "glp1": "GLP-1R",
    "glp-1r": "GLP-1R",
    "glp1r": "GLP-1R",
    "gipr": "GIPR",
    "gcgr": "GCGR",
    "sglt2": "SGLT2",
    "dpp4": "DPP-4",
    "dpp-4": "DPP-4",
    "pd1": "PD-1",
    "pd-1": "PD-1",
    "pdl1": "PD-L1",
    "pd-l1": "PD-L1",
    "tnf-a": "TNF-alpha",
    "tnfa": "TNF-alpha",
    "tnf alpha": "TNF-alpha",
    "tnf-alpha": "TNF-alpha",
    "tnfα": "TNF-alpha",
    "tumor necrosis factor": "TNF-alpha",
    "egfr": "EGFR",
    "her2": "HER2",
    "erbb2": "HER2",
    "cd20": "CD20",
    "bcr-abl": "BCR-ABL",
    "bcr abl": "BCR-ABL",
    "abl1": "BCR-ABL",
}


def _normalize_text(value: str) -> str:
    normalized = (value or "").strip().lower()
    normalized = normalized.replace("α", "a").replace("β", "b")
    normalized = re.sub(r"[_/]+", "-", normalized)
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized


def normalize_target_alias(value: str) -> str:
    normalized = _normalize_text(value)
    compact = normalized.replace(" ", "").replace("-", "")
    return TARGET_ALIASES.get(normalized) or TARGET_ALIASES.get(compact) or value.strip()


def _get_conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(str(_DB_PATH), check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _init_schema(_conn)
        _seed_if_empty(_conn)
        _upsert_seed_data(_conn)
    return _conn


def _init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS targets (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            type TEXT DEFAULT 'receptor',
            description TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS drug_targets (
            drug_name TEXT NOT NULL,
            target_id TEXT NOT NULL,
            mechanism TEXT DEFAULT '',
            PRIMARY KEY (drug_name, target_id),
            FOREIGN KEY (target_id) REFERENCES targets(id)
        );
        CREATE INDEX IF NOT EXISTS idx_drug_targets_drug ON drug_targets(drug_name);
        CREATE INDEX IF NOT EXISTS idx_drug_targets_target ON drug_targets(target_id);
    """)


def _seed_if_empty(conn: sqlite3.Connection) -> None:
    count = conn.execute("SELECT COUNT(*) FROM targets").fetchone()[0]
    if count > 0:
        return

    targets = [
        ("GLP-1R", "Glucagon-like peptide-1 receptor", "receptor"),
        ("GIPR", "Glucose-dependent insulinotropic polypeptide receptor", "receptor"),
        ("GCGR", "Glucagon receptor", "receptor"),
        ("CALCR/RAMP", "Calcitonin receptor / RAMP complex (amylin receptor)", "receptor"),
        ("SGLT2", "Sodium-glucose co-transporter 2", "transporter"),
        ("DPP-4", "Dipeptidyl peptidase-4", "enzyme"),
        ("PD-1", "Programmed cell death protein 1", "receptor"),
        ("PD-L1", "Programmed death-ligand 1", "ligand"),
        ("TNF-alpha", "Tumor necrosis factor alpha", "cytokine"),
        ("EGFR", "Epidermal growth factor receptor", "receptor"),
        ("HER2", "Human epidermal growth factor receptor 2", "receptor"),
        ("CD20", "B-lymphocyte antigen CD20", "surface antigen"),
        ("BCR-ABL", "Breakpoint cluster region-Abelson fusion kinase", "kinase"),
    ]
    conn.executemany("INSERT INTO targets (id, name, type) VALUES (?, ?, ?)", targets)

    drug_targets = [
        ("semaglutide", "GLP-1R", "agonist"),
        ("liraglutide", "GLP-1R", "agonist"),
        ("dulaglutide", "GLP-1R", "agonist"),
        ("exenatide", "GLP-1R", "agonist"),
        ("orforglipron", "GLP-1R", "agonist"),
        ("danuglipron", "GLP-1R", "agonist"),
        ("ecnoglutide", "GLP-1R", "agonist"),
        ("tirzepatide", "GLP-1R", "agonist"),
        ("tirzepatide", "GIPR", "agonist"),
        ("retatrutide", "GLP-1R", "agonist"),
        ("retatrutide", "GIPR", "agonist"),
        ("retatrutide", "GCGR", "agonist"),
        ("survodutide", "GLP-1R", "agonist"),
        ("survodutide", "GCGR", "agonist"),
        ("mazdutide", "GLP-1R", "agonist"),
        ("mazdutide", "GCGR", "agonist"),
        ("pemvidutide", "GLP-1R", "agonist"),
        ("pemvidutide", "GCGR", "agonist"),
        ("cagrisema", "GLP-1R", "agonist"),
        ("cagrisema", "CALCR/RAMP", "agonist"),
        ("adalimumab", "TNF-alpha", "antibody"),
        ("infliximab", "TNF-alpha", "antibody"),
        ("etanercept", "TNF-alpha", "fusion protein"),
        ("golimumab", "TNF-alpha", "antibody"),
        ("certolizumab pegol", "TNF-alpha", "antibody"),
        ("pembrolizumab", "PD-1", "antibody"),
        ("nivolumab", "PD-1", "antibody"),
        ("cemiplimab", "PD-1", "antibody"),
        ("atezolizumab", "PD-L1", "antibody"),
        ("durvalumab", "PD-L1", "antibody"),
        ("avelumab", "PD-L1", "antibody"),
        ("erlotinib", "EGFR", "inhibitor"),
        ("gefitinib", "EGFR", "inhibitor"),
        ("osimertinib", "EGFR", "inhibitor"),
        ("trastuzumab", "HER2", "antibody"),
        ("pertuzumab", "HER2", "antibody"),
        ("rituximab", "CD20", "antibody"),
        ("obinutuzumab", "CD20", "antibody"),
        ("imatinib", "BCR-ABL", "inhibitor"),
        ("dasatinib", "BCR-ABL", "inhibitor"),
    ]
    conn.executemany(
        "INSERT INTO drug_targets (drug_name, target_id, mechanism) VALUES (?, ?, ?)",
        drug_targets,
    )
    conn.commit()


def _upsert_seed_data(conn: sqlite3.Connection) -> None:
    targets = [
        ("GLP-1R", "Glucagon-like peptide-1 receptor", "receptor"),
        ("GIPR", "Glucose-dependent insulinotropic polypeptide receptor", "receptor"),
        ("GCGR", "Glucagon receptor", "receptor"),
        ("CALCR/RAMP", "Calcitonin receptor / RAMP complex (amylin receptor)", "receptor"),
        ("SGLT2", "Sodium-glucose co-transporter 2", "transporter"),
        ("DPP-4", "Dipeptidyl peptidase-4", "enzyme"),
        ("PD-1", "Programmed cell death protein 1", "receptor"),
        ("PD-L1", "Programmed death-ligand 1", "ligand"),
        ("TNF-alpha", "Tumor necrosis factor alpha", "cytokine"),
        ("EGFR", "Epidermal growth factor receptor", "receptor"),
        ("HER2", "Human epidermal growth factor receptor 2", "receptor"),
        ("CD20", "B-lymphocyte antigen CD20", "surface antigen"),
        ("BCR-ABL", "Breakpoint cluster region-Abelson fusion kinase", "kinase"),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO targets (id, name, type) VALUES (?, ?, ?)",
        targets,
    )

    drug_targets = [
        ("semaglutide", "GLP-1R", "agonist"),
        ("liraglutide", "GLP-1R", "agonist"),
        ("dulaglutide", "GLP-1R", "agonist"),
        ("exenatide", "GLP-1R", "agonist"),
        ("orforglipron", "GLP-1R", "agonist"),
        ("danuglipron", "GLP-1R", "agonist"),
        ("ecnoglutide", "GLP-1R", "agonist"),
        ("tirzepatide", "GLP-1R", "agonist"),
        ("tirzepatide", "GIPR", "agonist"),
        ("retatrutide", "GLP-1R", "agonist"),
        ("retatrutide", "GIPR", "agonist"),
        ("retatrutide", "GCGR", "agonist"),
        ("survodutide", "GLP-1R", "agonist"),
        ("survodutide", "GCGR", "agonist"),
        ("mazdutide", "GLP-1R", "agonist"),
        ("mazdutide", "GCGR", "agonist"),
        ("pemvidutide", "GLP-1R", "agonist"),
        ("pemvidutide", "GCGR", "agonist"),
        ("cagrisema", "GLP-1R", "agonist"),
        ("cagrisema", "CALCR/RAMP", "agonist"),
        ("adalimumab", "TNF-alpha", "antibody"),
        ("infliximab", "TNF-alpha", "antibody"),
        ("etanercept", "TNF-alpha", "fusion protein"),
        ("golimumab", "TNF-alpha", "antibody"),
        ("certolizumab pegol", "TNF-alpha", "antibody"),
        ("pembrolizumab", "PD-1", "antibody"),
        ("nivolumab", "PD-1", "antibody"),
        ("cemiplimab", "PD-1", "antibody"),
        ("atezolizumab", "PD-L1", "antibody"),
        ("durvalumab", "PD-L1", "antibody"),
        ("avelumab", "PD-L1", "antibody"),
        ("erlotinib", "EGFR", "inhibitor"),
        ("gefitinib", "EGFR", "inhibitor"),
        ("osimertinib", "EGFR", "inhibitor"),
        ("trastuzumab", "HER2", "antibody"),
        ("pertuzumab", "HER2", "antibody"),
        ("rituximab", "CD20", "antibody"),
        ("obinutuzumab", "CD20", "antibody"),
        ("imatinib", "BCR-ABL", "inhibitor"),
        ("dasatinib", "BCR-ABL", "inhibitor"),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO drug_targets (drug_name, target_id, mechanism) VALUES (?, ?, ?)",
        drug_targets,
    )
    conn.commit()


def get_targets_for_drug(drug_name: str) -> list[str]:
    conn = _get_conn()
    rows = conn.execute(
        "SELECT target_id FROM drug_targets WHERE drug_name = ?",
        (_normalize_text(drug_name),),
    ).fetchall()
    return [r["target_id"] for r in rows]


def get_drugs_for_target(target_id: str) -> list[str]:
    conn = _get_conn()
    canonical_target = normalize_target_alias(target_id)
    rows = conn.execute(
        "SELECT drug_name FROM drug_targets WHERE target_id = ?",
        (canonical_target,),
    ).fetchall()
    return [r["drug_name"] for r in rows]


def get_all_targets() -> list[dict]:
    conn = _get_conn()
    rows = conn.execute("SELECT id, name, type, description FROM targets").fetchall()
    return [dict(r) for r in rows]


def search_drugs_by_query(query: str) -> list[str]:
    """Return drug names matching query against target id/name (fuzzy), aliases, or direct drug name."""
    conn = _get_conn()
    normalized = _normalize_text(query)
    canonical_target = normalize_target_alias(query)
    q = f"%{normalized}%"

    seen, drugs = set(), []

    if canonical_target != query.strip():
        for drug in get_drugs_for_target(canonical_target):
            if drug not in seen:
                seen.add(drug)
                drugs.append(drug)

    target_rows = conn.execute(
        "SELECT id FROM targets WHERE LOWER(id) LIKE ? OR LOWER(name) LIKE ?",
        (q, q),
    ).fetchall()
    for row in target_rows:
        for drug in get_drugs_for_target(row["id"]):
            if drug not in seen:
                seen.add(drug)
                drugs.append(drug)

    if not drugs:
        rows = conn.execute(
            "SELECT DISTINCT drug_name FROM drug_targets WHERE LOWER(drug_name) LIKE ?",
            (q,),
        ).fetchall()
        drugs = [r["drug_name"] for r in rows]

    return drugs


def extract_targets_from_text(drug_names: list[str], llm_targets: list[str]) -> list[str]:
    """Merge targets from LLM extraction and KB lookup, deduplicated."""
    normalized_targets = {normalize_target_alias(t) for t in llm_targets if (t or "").strip()}
    for drug in drug_names:
        normalized_targets.update(get_targets_for_drug(drug))
    return sorted(t for t in normalized_targets if t)
