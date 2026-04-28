"""Unified LLM client supporting Anthropic and OpenAI-compatible APIs."""

from __future__ import annotations

from typing import Any

import anthropic

from config.settings import settings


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
