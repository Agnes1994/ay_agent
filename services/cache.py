"""Disk cache for search results and LLM reports.

Cached entries are JSON files stored under `data/cache/`.
Each entry records a timestamp; lookups treat entries older than `ttl` as stale.
"""

import hashlib
import json
import time
from pathlib import Path

from config.settings import settings

CACHE_DIR = Path(settings.cache_dir)

# Default TTL in seconds (7 days)
DEFAULT_TTL = 7 * 24 * 3600


def _key(namespace: str, query: str) -> str:
    """Deterministic filename from namespace + query."""
    h = hashlib.sha256(f"{namespace}:{query}".encode()).hexdigest()[:16]
    return f"{namespace}_{h}"


def get(namespace: str, query: str, ttl: int = DEFAULT_TTL):
    """Return cached data or None if missing / expired."""
    path = CACHE_DIR / f"{_key(namespace, query)}.json"
    if not path.exists():
        return None
    try:
        entry = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    if time.time() - entry.get("ts", 0) > ttl:
        return None
    return entry.get("data")


def put(namespace: str, query: str, data):
    """Write data to cache."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / f"{_key(namespace, query)}.json"
    entry = {"ts": time.time(), "query": query, "data": data}
    path.write_text(json.dumps(entry, ensure_ascii=False, default=str), encoding="utf-8")


def invalidate(namespace: str, query: str):
    """Remove a specific cache entry."""
    path = CACHE_DIR / f"{_key(namespace, query)}.json"
    path.unlink(missing_ok=True)
