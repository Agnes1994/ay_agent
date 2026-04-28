"""Unified LLM client supporting Anthropic and OpenAI-compatible APIs."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

import anthropic

from config.settings import settings

logger = logging.getLogger(__name__)


def get_provider_label() -> str:
    """Return a user-facing provider label."""
    provider = settings.llm_provider.lower().strip()
    if provider == "anthropic":
        return "Anthropic Claude"
    if provider in {"openai", "openai_compatible"}:
        return "OpenAI-compatible"
    return provider or "LLM"


def _normalized_provider() -> str:
    provider = settings.llm_provider.lower().strip()
    if provider not in {"anthropic", "openai", "openai_compatible"}:
        raise ValueError(
            "Unsupported LLM_PROVIDER. Use one of: anthropic, openai, openai_compatible."
        )
    return provider


def _openai_client_kwargs() -> dict[str, Any]:
    kwargs: dict[str, Any] = {"api_key": settings.openai_api_key}
    if settings.openai_base_url:
        kwargs["base_url"] = settings.openai_base_url
    return kwargs


def _extract_openai_text(response: Any) -> str:
    if getattr(response, "choices", None):
        message = response.choices[0].message
        content = getattr(message, "content", "")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts = []
            for item in content:
                if hasattr(item, "text") and item.text:
                    parts.append(item.text)
                elif isinstance(item, dict) and item.get("text"):
                    parts.append(item["text"])
            return "\n".join(parts)
    raise ValueError("OpenAI response did not include any text content.")


def _get_async_openai_client():
    try:
        from openai import AsyncOpenAI
    except ImportError as exc:
        raise ImportError(
            "OpenAI SDK is not installed. Run `pip install -r requirements.txt` "
            "or `pip install openai` before using LLM_PROVIDER=openai/openai_compatible."
        ) from exc
    return AsyncOpenAI(**_openai_client_kwargs())


def _get_openai_client():
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise ImportError(
            "OpenAI SDK is not installed. Run `pip install -r requirements.txt` "
            "or `pip install openai` before using LLM_PROVIDER=openai/openai_compatible."
        ) from exc
    return OpenAI(**_openai_client_kwargs())


async def generate_text(
    *,
    system: str,
    user: str | None = None,
    messages: list[dict[str, Any]] | None = None,
    max_tokens: int = 2000,
) -> str:
    """Generate text with the configured provider."""
    provider = _normalized_provider()
    model = settings.active_llm_model
    payload = messages or []
    if user is not None:
        payload = [{"role": "user", "content": user}]

    if provider == "anthropic":
        client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        response = await client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=payload,
        )
        return response.content[0].text

    client = _get_async_openai_client()
    response = await client.chat.completions.create(
        model=model,
        max_tokens=max_tokens,
        messages=[{"role": "system", "content": system}, *payload],
    )
    return _extract_openai_text(response)


def generate_text_sync(
    *,
    system: str,
    user: str | None = None,
    messages: list[dict[str, Any]] | None = None,
    max_tokens: int = 2000,
) -> str:
    """Synchronous text generation for Streamlit page handlers."""
    provider = _normalized_provider()
    model = settings.active_llm_model
    payload = messages or []
    if user is not None:
        payload = [{"role": "user", "content": user}]

    if provider == "anthropic":
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        response = client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=payload,
        )
        return response.content[0].text

    client = _get_openai_client()
    response = client.chat.completions.create(
        model=model,
        max_tokens=max_tokens,
        messages=[{"role": "system", "content": system}, *payload],
    )
    return _extract_openai_text(response)


def _strip_code_fence(content: str) -> str:
    """剥离 ```json / ``` 包裹，便于纯文本回退路径解析。"""
    text = content.strip()
    if text.startswith("```"):
        # 去掉首行围栏 + 尾部 ```
        text = re.sub(r"^```[a-zA-Z0-9]*\n?", "", text)
        if text.endswith("```"):
            text = text[: -len("```")]
    return text.strip()


def _coerce_json(content: str) -> dict | list | None:
    """先直接解析，失败再尝试在文本中提取首段 {...} 或 [...]。"""
    candidates = [content, _strip_code_fence(content)]
    for raw in candidates:
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            continue
    # 兜底：抓最外层 JSON 对象/数组
    match = re.search(r"(\{.*\}|\[.*\])", content, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            return None
    return None


async def generate_json(
    *,
    system: str,
    user: str,
    max_tokens: int = 3000,
    retries: int = 1,
) -> dict | list | None:
    """让 LLM 输出 JSON，失败重试一次再降级返回 None。

    优先使用 provider 的 structured output：
    - OpenAI / 兼容服务：response_format={"type": "json_object"}
    - Anthropic：靠 prompt 约束 + JSON 提取
    返回 None 表示 LLM 多次尝试都给不出可解析 JSON，调用方应走兜底逻辑。
    """
    provider = _normalized_provider()
    model = settings.active_llm_model

    last_err: str = ""
    for attempt in range(retries + 1):
        try:
            if provider == "anthropic":
                client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
                response = await client.messages.create(
                    model=model,
                    max_tokens=max_tokens,
                    system=system + "\n\nReturn ONLY a valid JSON object. No prose, no code fences.",
                    messages=[{"role": "user", "content": user}],
                )
                text = response.content[0].text
            else:
                client = _get_async_openai_client()
                response = await client.chat.completions.create(
                    model=model,
                    max_tokens=max_tokens,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    response_format={"type": "json_object"},
                )
                text = _extract_openai_text(response)

            parsed = _coerce_json(text)
            if parsed is not None:
                return parsed
            last_err = "JSON parse failed"
        except Exception as exc:  # noqa: BLE001 - 边界统一兜底
            last_err = f"{type(exc).__name__}: {exc}"
            logger.warning("[generate_json] attempt %d failed: %s", attempt + 1, last_err)

    logger.error("[generate_json] giving up after %d attempts: %s", retries + 1, last_err)
    return None
