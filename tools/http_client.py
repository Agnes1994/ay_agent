"""Shared async HTTP client with caching."""

import hashlib
import json
import logging
import time
from pathlib import Path

import httpx
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from config.settings import settings

logger = logging.getLogger(__name__)

_HEADERS = {"User-Agent": "AY-Agent/1.0"}
_TIMEOUT = 30.0

# 对网络层瞬时错误（连接失败、超时、5xx）做指数退避重试
_RETRYABLE = (
    httpx.ConnectError,
    httpx.ReadTimeout,
    httpx.ConnectTimeout,
    httpx.RemoteProtocolError,
)


def _is_retryable_status(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in (429, 500, 502, 503, 504)
    return isinstance(exc, _RETRYABLE)


_retry_decorator = retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=8),
    retry=retry_if_exception(_is_retryable_status),
    reraise=True,
    before_sleep=lambda rs: logger.warning(
        "[http] retrying after %s (attempt %d)",
        rs.outcome.exception() if rs.outcome else "?",
        rs.attempt_number,
    ),
)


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


@_retry_decorator
async def _get_json(url: str, params: dict | None) -> dict:
    async with httpx.AsyncClient(timeout=_TIMEOUT, headers=_HEADERS, follow_redirects=True) as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        return resp.json()


@_retry_decorator
async def _get_text(url: str, params: dict | None) -> str:
    async with httpx.AsyncClient(timeout=_TIMEOUT, headers=_HEADERS, follow_redirects=True) as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        return resp.text


async def fetch_json(
    url: str,
    params: dict | None = None,
    use_cache: bool = True,
    cache_max_age: int = 86400,
) -> dict:
    """Async GET 返回 JSON，可选缓存；遇到 5xx/429/网络错误自动指数退避重试。"""
    if use_cache:
        cached = get_cache(url, params, cache_max_age)
        if cached is not None:
            return cached

    data = await _get_json(url, params)

    if use_cache:
        set_cache(url, params, data)

    return data


async def fetch_xml(url: str, params: dict | None = None) -> str:
    """Async GET 返回原始 XML 文本，带重试。"""
    return await _get_text(url, params)
