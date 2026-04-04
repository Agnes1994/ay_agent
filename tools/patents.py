"""Patent search tool - uses seed data with optional SerpAPI integration."""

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


async def search_seed(query: str) -> list[dict]:
    """Search patents from seed data by keyword match."""
    data = _load_seed()
    query_lower = query.lower()

    results = []
    for item in data:
        searchable = f"{item.get('title', '')} {item.get('drug', '')} {item.get('assignee', '')} {item.get('abstract', '')}".lower()
        if any(term in searchable for term in query_lower.split()):
            results.append(item)

    return results


async def search_serpapi(query: str, max_results: int = 10) -> list[dict]:
    """Search Google Patents via SerpAPI (requires SERPAPI_KEY)."""
    if not settings.serpapi_key:
        return []

    params = {
        "engine": "google_patents",
        "q": query,
        "num": max_results,
        "api_key": settings.serpapi_key,
    }
    try:
        data = await fetch_json("https://serpapi.com/search", params=params, use_cache=True)
    except Exception:
        return []

    results = []
    for item in data.get("organic_results", []):
        results.append({
            "patent_id": item.get("patent_id", ""),
            "title": item.get("title", ""),
            "assignee": item.get("assignee", ""),
            "filing_date": item.get("filing_date", ""),
            "grant_date": item.get("grant_date", ""),
            "expiry_estimate": "",
            "abstract": item.get("snippet", ""),
            "url": item.get("pdf", item.get("link", "")),
        })

    return results


async def search(query: str, max_results: int = 10) -> list[dict]:
    """Search patents - tries seed data first, then SerpAPI if available."""
    seed_results = await search_seed(query)
    if seed_results:
        return seed_results[:max_results]

    serpapi_results = await search_serpapi(query, max_results)
    if serpapi_results:
        return serpapi_results

    return _load_seed()[:max_results]
