"""Shared HTTP client with caching (synchronous)."""

import hashlib
import json
import time
from pathlib import Path

import httpx

from config.settings import settings


def _cache_key(url: str, params: dict | None) -> str:
    raw = f"{url}|{json.dumps(params or {}, sort_keys=True)}"
    return hashlib.md5(raw.encode()).hexdigest()


def _cache_path(key: str) -> Path:
    cache_dir = Path(settings.cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / f"{key}.json"


def get_cache(url: str, params: dict | None = None, max_age: int = 86400) -> dict | None:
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


def fetch_json(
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

    with httpx.Client(timeout=30.0, headers={"User-Agent": "AY-Agent/1.0"}, follow_redirects=True) as client:
        resp = client.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()

    if use_cache:
        set_cache(url, params, data)

    return data


def fetch_xml(url: str, params: dict | None = None) -> str:
    """GET request returning raw XML text."""
    with httpx.Client(timeout=30.0, headers={"User-Agent": "AY-Agent/1.0"}, follow_redirects=True) as client:
        resp = client.get(url, params=params)
        resp.raise_for_status()
        return resp.text
