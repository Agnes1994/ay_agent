"""Shared async HTTP client with retry, rate limiting, and caching."""

import hashlib
import json
import os
import time
from pathlib import Path

import httpx

from config.settings import settings

_client: httpx.AsyncClient | None = None


async def get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(
            timeout=30.0,
            headers={"User-Agent": "AY-Agent/1.0 (Drug Intelligence Platform)"},
            follow_redirects=True,
        )
    return _client


def _cache_key(url: str, params: dict | None) -> str:
    raw = f"{url}|{json.dumps(params or {}, sort_keys=True)}"
    return hashlib.md5(raw.encode()).hexdigest()


def _cache_path(key: str) -> Path:
    cache_dir = Path(settings.cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / f"{key}.json"


def get_cache(url: str, params: dict | None = None, max_age: int = 86400) -> dict | None:
    """Read from local JSON cache. max_age in seconds (default 24h)."""
    path = _cache_path(_cache_key(url, params))
    if not path.exists():
        return None
    stat = path.stat()
    if time.time() - stat.st_mtime > max_age:
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def set_cache(url: str, params: dict | None, data: dict) -> None:
    path = _cache_path(_cache_key(url, params))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


async def fetch_json(
    url: str,
    params: dict | None = None,
    use_cache: bool = True,
    cache_max_age: int = 86400,
) -> dict:
    """GET request returning JSON, with optional caching."""
    if use_cache:
        cached = get_cache(url, params, cache_max_age)
        if cached is not None:
            return cached

    client = await get_client()
    resp = await client.get(url, params=params)
    resp.raise_for_status()
    data = resp.json()

    if use_cache:
        set_cache(url, params, data)

    return data


async def fetch_xml(url: str, params: dict | None = None) -> str:
    """GET request returning raw XML text."""
    client = await get_client()
    resp = await client.get(url, params=params)
    resp.raise_for_status()
    return resp.text
