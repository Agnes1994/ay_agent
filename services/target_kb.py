"""Local Target Knowledge Base (SQLite).

Purpose:
- Store frequently used targets + aliases locally to reduce repeated LLM token usage.
- Provide fast target normalization and lookup from free-text queries.
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Iterable

from config.settings import settings

_SCHEMA_VERSION = 1

_alias_cache: dict[str, str] | None = None  # normalized_alias -> canonical_name
_name_cache: dict[str, dict] | None = None  # canonical_name -> target_record


def _db_path() -> Path:
    return Path(getattr(settings, "target_kb_path", "data/kb/targets.db"))


def _connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def ensure_initialized(seed_path: str | None = "data/seed/glp1_targets.json") -> None:
    """Create schema and (optionally) import seed targets if DB is empty."""
    with _connect() as conn:
        _create_schema(conn)
        _ensure_meta(conn)

        cur = conn.execute("SELECT COUNT(1) AS cnt FROM targets")
        cnt = int(cur.fetchone()["cnt"])
        if cnt == 0 and seed_path:
            _import_seed(conn, seed_path)

    _invalidate_caches()


def _create_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS meta (
          key TEXT PRIMARY KEY,
          value TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS targets (
          name TEXT PRIMARY KEY,
          full_name TEXT,
          gene_symbol TEXT,
          uniprot_id TEXT,
          target_type TEXT,
          description TEXT,
          extra_json TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS aliases (
          alias_norm TEXT PRIMARY KEY,
          alias_raw TEXT NOT NULL,
          target_name TEXT NOT NULL,
          FOREIGN KEY(target_name) REFERENCES targets(name)
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_alias_target ON aliases(target_name)")


def _ensure_meta(conn: sqlite3.Connection) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO meta(key, value) VALUES(?, ?)",
        ("schema_version", str(_SCHEMA_VERSION)),
    )


def _import_seed(conn: sqlite3.Connection, seed_path: str) -> None:
    path = Path(seed_path)
    if not path.exists():
        return

    data = json.loads(path.read_text(encoding="utf-8"))
    for t in data:
        upsert_target(
            {
                "name": t.get("name", ""),
                "full_name": t.get("full_name", ""),
                "gene_symbol": t.get("gene_symbol", ""),
                "uniprot_id": t.get("uniprot_id", ""),
                "target_type": t.get("type", ""),
                "description": t.get("biological_function", ""),
                "extra": t,
            },
            conn=conn,
        )
        _upsert_default_aliases(t, conn=conn)


def upsert_target(target: dict, *, conn: sqlite3.Connection | None = None) -> None:
    """Insert/update a target record."""
    name = (target.get("name") or "").strip()
    if not name:
        return

    close_after = False
    if conn is None:
        conn = _connect()
        close_after = True

    try:
        extra = target.get("extra")
        extra_json = json.dumps(extra, ensure_ascii=False) if isinstance(extra, (dict, list)) else None
        conn.execute(
            """
            INSERT INTO targets(name, full_name, gene_symbol, uniprot_id, target_type, description, extra_json)
            VALUES(?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
              full_name=excluded.full_name,
              gene_symbol=excluded.gene_symbol,
              uniprot_id=excluded.uniprot_id,
              target_type=excluded.target_type,
              description=excluded.description,
              extra_json=excluded.extra_json
            """,
            (
                name,
                target.get("full_name"),
                target.get("gene_symbol"),
                target.get("uniprot_id"),
                target.get("target_type"),
                target.get("description"),
                extra_json,
            ),
        )
        conn.commit()
    finally:
        if close_after:
            conn.close()

    _invalidate_caches()


def upsert_alias(alias_raw: str, target_name: str, *, conn: sqlite3.Connection | None = None) -> None:
    """Register an alias pointing to a canonical target name."""
    alias_raw = (alias_raw or "").strip()
    target_name = (target_name or "").strip()
    if not (alias_raw and target_name):
        return

    alias_norm = normalize(alias_raw)
    if not alias_norm:
        return

    close_after = False
    if conn is None:
        conn = _connect()
        close_after = True

    try:
        conn.execute(
            """
            INSERT INTO aliases(alias_norm, alias_raw, target_name)
            VALUES(?, ?, ?)
            ON CONFLICT(alias_norm) DO UPDATE SET
              alias_raw=excluded.alias_raw,
              target_name=excluded.target_name
            """,
            (alias_norm, alias_raw, target_name),
        )
        conn.commit()
    finally:
        if close_after:
            conn.close()

    _invalidate_caches()


def get_target(name: str) -> dict | None:
    """Fetch a target record by canonical name."""
    ensure_initialized()
    _load_caches()

    if _name_cache is None:
        return None

    return _name_cache.get(name)


def search_targets(query: str, limit: int = 10) -> list[dict]:
    """Search targets by name/full_name/gene_symbol (simple LIKE query)."""
    ensure_initialized()
    q = (query or "").strip()
    if not q:
        return []

    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT name, full_name, gene_symbol, uniprot_id, target_type, description, extra_json
            FROM targets
            WHERE name LIKE ? OR full_name LIKE ? OR gene_symbol LIKE ?
            LIMIT ?
            """,
            (f"%{q}%", f"%{q}%", f"%{q}%", limit),
        ).fetchall()
    return [_row_to_target_dict(r) for r in rows]


def resolve_canonical_target(text_or_target: str) -> str | None:
    """Resolve a free-text mention or alias to a canonical target name."""
    ensure_initialized()
    _load_caches()

    t = (text_or_target or "").strip()
    if not t:
        return None

    # Direct hit by canonical name
    if _name_cache and t in _name_cache:
        return t

    norm = normalize(t)
    if not norm:
        return None

    if _alias_cache and norm in _alias_cache:
        return _alias_cache[norm]

    # Fallback: try fuzzy search in DB (name contains)
    matches = search_targets(t, limit=1)
    if matches:
        return matches[0]["name"]

    return None


def extract_targets_from_text(text: str, *, max_targets: int = 5) -> list[str]:
    """Extract canonical target names from text using local alias table."""
    ensure_initialized()
    _load_caches()

    if not text:
        return []

    if not _alias_cache:
        return []

    text_lower = text.lower()
    found: list[str] = []
    seen = set()

    # Match by raw token boundaries for common patterns (e.g. "GPR43", "GLP-1R", "GLP1R").
    # We scan all aliases (usually small for "common targets" KB). This is fast enough.
    for alias_norm, canonical in _alias_cache.items():
        # Reconstruct a simple candidate token set for boundary matching.
        # alias_norm removes separators; for matching we also check canonical name and gene symbol.
        # To reduce false positives, require the canonical or raw alias to appear as a token-ish string.
        # Example: "glp1r" should match "GLP1R" or "GLP-1R" in text.
        if alias_norm in normalize(text_lower):
            if canonical not in seen:
                found.append(canonical)
                seen.add(canonical)
                if len(found) >= max_targets:
                    break

    # Extra pass: detect explicit "GPRxx" patterns even if missing in aliases
    # (helps for new targets not seeded yet; still avoids LLM).
    for m in re.finditer(r"\bGPR\d+\b", text, flags=re.IGNORECASE):
        cand = m.group(0)
        canonical = resolve_canonical_target(cand)
        if canonical and canonical not in seen:
            found.append(canonical)
            seen.add(canonical)
            if len(found) >= max_targets:
                break

    return found


def normalize(s: str) -> str:
    """Normalize an alias for consistent matching."""
    s = (s or "").strip().lower()
    if not s:
        return ""
    # Remove common separators
    s = re.sub(r"[\s\-_:/()]+", "", s)
    # Keep alnum only
    s = re.sub(r"[^a-z0-9]+", "", s)
    return s


def _upsert_default_aliases(seed_target: dict, *, conn: sqlite3.Connection) -> None:
    name = (seed_target.get("name") or "").strip()
    gene = (seed_target.get("gene_symbol") or "").strip()
    full_name = (seed_target.get("full_name") or "").strip()
    if not name:
        return

    aliases: list[str] = [name]
    if gene:
        aliases.append(gene)
    if full_name:
        aliases.append(full_name)

    # Common formatting variants for things like "GLP-1R" <-> "GLP1R"
    aliases.append(name.replace("-", ""))
    aliases.append(name.replace(" ", ""))
    if gene:
        aliases.append(gene.replace("-", ""))

    for a in _dedupe_preserve_order(aliases):
        upsert_alias(a, name, conn=conn)


def _dedupe_preserve_order(items: Iterable[str]) -> list[str]:
    out: list[str] = []
    seen = set()
    for it in items:
        it = (it or "").strip()
        if not it:
            continue
        if it not in seen:
            seen.add(it)
            out.append(it)
    return out


def _load_caches() -> None:
    global _alias_cache, _name_cache
    if _alias_cache is not None and _name_cache is not None:
        return

    ensure_initialized()
    with _connect() as conn:
        alias_rows = conn.execute("SELECT alias_norm, target_name FROM aliases").fetchall()
        target_rows = conn.execute(
            "SELECT name, full_name, gene_symbol, uniprot_id, target_type, description, extra_json FROM targets"
        ).fetchall()

    _alias_cache = {r["alias_norm"]: r["target_name"] for r in alias_rows}
    _name_cache = {r["name"]: _row_to_target_dict(r) for r in target_rows}


def _invalidate_caches() -> None:
    global _alias_cache, _name_cache
    _alias_cache = None
    _name_cache = None


def _row_to_target_dict(row: sqlite3.Row) -> dict:
    extra = None
    if row["extra_json"]:
        try:
            extra = json.loads(row["extra_json"])
        except Exception:
            extra = None
    return {
        "name": row["name"],
        "full_name": row["full_name"] or "",
        "gene_symbol": row["gene_symbol"] or "",
        "uniprot_id": row["uniprot_id"] or "",
        "type": row["target_type"] or "",
        "description": row["description"] or "",
        "extra": extra,
    }

