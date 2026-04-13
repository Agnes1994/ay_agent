"""Target knowledge base - SQLite-backed store for biological targets and drug-target mappings."""

import sqlite3
from pathlib import Path

_DB_PATH = Path("data/target_kb.db")
_conn: sqlite3.Connection | None = None


def _get_conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(str(_DB_PATH), check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _init_schema(_conn)
        _seed_if_empty(_conn)
    return _conn


def _init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS targets (
            id TEXT PRIMARY KEY,          -- e.g. "GLP-1R"
            name TEXT NOT NULL,           -- e.g. "Glucagon-like peptide-1 receptor"
            type TEXT DEFAULT 'receptor', -- receptor, enzyme, transporter, etc.
            description TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS drug_targets (
            drug_name TEXT NOT NULL,      -- generic name, lowercase
            target_id TEXT NOT NULL,
            mechanism TEXT DEFAULT '',    -- agonist, antagonist, inhibitor, etc.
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
    ]
    conn.executemany(
        "INSERT INTO targets (id, name, type) VALUES (?, ?, ?)", targets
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
    ]
    conn.executemany(
        "INSERT INTO drug_targets (drug_name, target_id, mechanism) VALUES (?, ?, ?)",
        drug_targets,
    )
    conn.commit()


def get_targets_for_drug(drug_name: str) -> list[str]:
    """Return target IDs for a given drug name."""
    conn = _get_conn()
    rows = conn.execute(
        "SELECT target_id FROM drug_targets WHERE drug_name = ?",
        (drug_name.lower(),),
    ).fetchall()
    return [r["target_id"] for r in rows]


def get_drugs_for_target(target_id: str) -> list[str]:
    """Return drug names that act on a given target."""
    conn = _get_conn()
    rows = conn.execute(
        "SELECT drug_name FROM drug_targets WHERE target_id = ?",
        (target_id,),
    ).fetchall()
    return [r["drug_name"] for r in rows]


def get_all_targets() -> list[dict]:
    """Return all known targets."""
    conn = _get_conn()
    rows = conn.execute("SELECT id, name, type, description FROM targets").fetchall()
    return [dict(r) for r in rows]


def extract_targets_from_text(drug_names: list[str], llm_targets: list[str]) -> list[str]:
    """Merge targets from LLM extraction and KB lookup, deduplicated."""
    all_targets = set(llm_targets)
    for drug in drug_names:
        all_targets.update(get_targets_for_drug(drug))
    return sorted(all_targets)
