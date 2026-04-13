"""Patent search tool - uses seed data with optional SerpAPI."""

import json
from pathlib import Path

from config.settings import settings
from tools.http_client import fetch_json

_SEED_PATH = Path("data/seed/glp1_patents.json")
_cache: list[dict] | None = None


def _load_seed() -> list[dict]:
    global _cache
    if _cache is not None:
        return _cache
    if _SEED_PATH.exists():
        with open(_SEED_PATH, "r", encoding="utf-8") as f:
            _cache = json.load(f)
    else:
        _cache = []
    return _cache


async def search(query: str, max_results: int = 10) -> list[dict]:
    # Seed data first
    data = _load_seed()
    query_lower = query.lower()
    results = []
    for item in data:
        searchable = f"{item.get('title', '')} {item.get('drug', '')} {item.get('assignee', '')} {item.get('abstract', '')}".lower()
        if any(term in searchable for term in query_lower.split()):
            results.append(item)

    if results:
        return results[:max_results]

    # Fallback: return all seed data
    return data[:max_results]
