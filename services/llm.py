"""Unified LLM client supporting Anthropic and OpenAI-compatible APIs。

附带轻量 token 用量统计：每次调用自动写日志 + 累计到模块级 ``_usage``。
调用方可以通过 ``get_usage_snapshot()`` 取当前总量，``reset_usage()`` 清零。
完整的 telemetry（thread-local、Langfuse 上报、Streamlit 侧边栏面板）属于 P1-4 范畴；
这里先用一个够 demo 用的最小实现，避免破坏现有调用点。
"""

from __future__ import annotations

import json
import logging
import re
import threading
from typing import Any

import anthropic

from config.settings import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Token 用量统计
# ---------------------------------------------------------------------------

# 单次 LLM 调用硬超时（秒）。Anthropic / OpenAI SDK 默认 timeout 都很宽松，
# 网络抖动时会让 await 挂在 600s 不返回，进而拖垮整条 LangGraph。
#
# 调优历史：
# - 初版 60s：太紧，reporter 生成 5000-token 双语报告时网络一抖就 APITimeoutError
# - 当前 180s：兼顾"网络挂死能尽快抛出" + "正常长生成有余量"
# - 单次调用希望更短的，传 ``call_timeout`` 参数局部覆盖
_LLM_CALL_TIMEOUT_S = 180.0


# 价格表：USD per 1M tokens (input, output)。未知模型按 Sonnet 估算。
# 数字会随 Anthropic / OpenAI 官方调整而漂移，仅用于 demo 展示量级，不保证精确。
_PRICE_USD_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-opus-4-7": (15.0, 75.0),
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-haiku-4-5": (1.0, 5.0),
    "claude-haiku-4-5-20251001": (1.0, 5.0),
    "gpt-4o": (2.50, 10.0),
    "gpt-4o-mini": (0.15, 0.60),
}
_DEFAULT_PRICE = (3.0, 15.0)

_usage_lock = threading.Lock()
_usage: dict[str, Any] = {
    "calls": 0,
    "input_tokens": 0,
    "output_tokens": 0,
    "cost_usd": 0.0,
    "by_model": {},  # model -> {"calls", "input_tokens", "output_tokens", "cost_usd"}
}


def _price_for(model: str) -> tuple[float, float]:
    return _PRICE_USD_PER_MTOK.get(model, _DEFAULT_PRICE)


def _record_usage(model: str, input_tokens: int, output_tokens: int, label: str = "") -> None:
    """累加一次调用的 token 用量，并写一条结构化日志。"""
    if not input_tokens and not output_tokens:
        return
    pin, pout = _price_for(model)
    cost = (input_tokens * pin + output_tokens * pout) / 1_000_000

    with _usage_lock:
        _usage["calls"] += 1
        _usage["input_tokens"] += input_tokens
        _usage["output_tokens"] += output_tokens
        _usage["cost_usd"] += cost
        bucket = _usage["by_model"].setdefault(
            model,
            {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0},
        )
        bucket["calls"] += 1
        bucket["input_tokens"] += input_tokens
        bucket["output_tokens"] += output_tokens
        bucket["cost_usd"] += cost

    logger.info(
        "[llm.usage] model=%s label=%s in=%d out=%d cost=$%.5f | total: calls=%d in=%d out=%d cost=$%.4f",
        model, label or "-", input_tokens, output_tokens, cost,
        _usage["calls"], _usage["input_tokens"], _usage["output_tokens"], _usage["cost_usd"],
    )


def _extract_anthropic_usage(response: Any) -> tuple[int, int]:
    usage = getattr(response, "usage", None)
    if usage is None:
        return 0, 0
    return int(getattr(usage, "input_tokens", 0) or 0), int(getattr(usage, "output_tokens", 0) or 0)


def _extract_openai_usage(response: Any) -> tuple[int, int]:
    usage = getattr(response, "usage", None)
    if usage is None:
        return 0, 0
    return int(getattr(usage, "prompt_tokens", 0) or 0), int(getattr(usage, "completion_tokens", 0) or 0)


def get_usage_snapshot() -> dict[str, Any]:
    """返回当前累计的 LLM 用量与成本的深拷贝快照，便于 UI / 日志读取。"""
    with _usage_lock:
        return {
            "calls": _usage["calls"],
            "input_tokens": _usage["input_tokens"],
            "output_tokens": _usage["output_tokens"],
            "cost_usd": round(_usage["cost_usd"], 6),
            "by_model": {
                m: {**stats, "cost_usd": round(stats["cost_usd"], 6)}
                for m, stats in _usage["by_model"].items()
            },
        }


def reset_usage() -> None:
    """清零累计用量（典型场景：每个会话 / 每次 run_agent 开始前调用）。"""
    with _usage_lock:
        _usage["calls"] = 0
        _usage["input_tokens"] = 0
        _usage["output_tokens"] = 0
        _usage["cost_usd"] = 0.0
        _usage["by_model"].clear()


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
    label: str = "generate_text",
) -> str:
    """Generate text with the configured provider。``label`` 进日志便于按节点归因。"""
    provider = _normalized_provider()
    model = settings.active_llm_model
    payload = messages or []
    if user is not None:
        payload = [{"role": "user", "content": user}]

    if provider == "anthropic":
        client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key, timeout=_LLM_CALL_TIMEOUT_S)
        response = await client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=payload,
        )
        _record_usage(model, *_extract_anthropic_usage(response), label=label)
        return response.content[0].text

    client = _get_async_openai_client()
    response = await client.with_options(timeout=_LLM_CALL_TIMEOUT_S).chat.completions.create(
        model=model,
        max_tokens=max_tokens,
        messages=[{"role": "system", "content": system}, *payload],
    )
    _record_usage(model, *_extract_openai_usage(response), label=label)
    return _extract_openai_text(response)


def generate_text_sync(
    *,
    system: str,
    user: str | None = None,
    messages: list[dict[str, Any]] | None = None,
    max_tokens: int = 2000,
    label: str = "generate_text_sync",
) -> str:
    """Synchronous text generation for Streamlit page handlers。"""
    provider = _normalized_provider()
    model = settings.active_llm_model
    payload = messages or []
    if user is not None:
        payload = [{"role": "user", "content": user}]

    if provider == "anthropic":
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key, timeout=_LLM_CALL_TIMEOUT_S)
        response = client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=payload,
        )
        _record_usage(model, *_extract_anthropic_usage(response), label=label)
        return response.content[0].text

    client = _get_openai_client()
    response = client.with_options(timeout=_LLM_CALL_TIMEOUT_S).chat.completions.create(
        model=model,
        max_tokens=max_tokens,
        messages=[{"role": "system", "content": system}, *payload],
    )
    _record_usage(model, *_extract_openai_usage(response), label=label)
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
    label: str = "generate_json",
) -> dict | list | None:
    """让 LLM 输出 JSON，失败重试一次再降级返回 None。

    优先使用 provider 的 structured output：
    - OpenAI / 兼容服务：response_format={"type": "json_object"}
    - Anthropic：assistant prefill ``{`` 强制 JSON 开头 + 严格 prompt 约束
    返回 None 表示 LLM 多次尝试都给不出可解析 JSON，调用方应走兜底逻辑。

    Anthropic prefill 技巧
    ----------------------
    给 messages 追加一条 ``{"role": "assistant", "content": "{"}``，让模型从
    左花括号开始续写。这样无论 prompt 多复杂，输出第一个 token 必然是 ``{``，
    后续也只能继续合法 JSON。重新拼回 ``"{" + text`` 即可。
    """
    provider = _normalized_provider()
    model = settings.active_llm_model

    # 某些 Anthropic 模型（thinking / extended reasoning 类）不支持 assistant
    # message prefill；首次 400 后切换到无 prefill 模式并记忆，整轮重试都不再带。
    use_prefill = True
    strict_system = (
        "\n\nReturn ONLY a single valid JSON object. "
        "No prose, no markdown, no code fences. "
        "If a field has no data, return an empty list/string instead of omitting it."
    )

    last_err: str = ""
    for attempt in range(retries + 1):
        try:
            if provider == "anthropic":
                client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key, timeout=_LLM_CALL_TIMEOUT_S)
                messages: list[dict[str, Any]] = [{"role": "user", "content": user}]
                if use_prefill:
                    messages.append({"role": "assistant", "content": "{"})
                try:
                    response = await client.messages.create(
                        model=model,
                        max_tokens=max_tokens,
                        system=system + strict_system,
                        messages=messages,
                    )
                except anthropic.BadRequestError as exc:
                    # 当前模型不支持 prefill —— 降级到无 prefill，重新发一次
                    msg = str(exc).lower()
                    if use_prefill and "prefill" in msg:
                        logger.info(
                            "[generate_json:%s] 模型不支持 prefill，降级到纯 prompt 约束",
                            label,
                        )
                        use_prefill = False
                        response = await client.messages.create(
                            model=model,
                            max_tokens=max_tokens,
                            system=system + strict_system,
                            messages=[{"role": "user", "content": user}],
                        )
                    else:
                        raise
                _record_usage(model, *_extract_anthropic_usage(response), label=f"{label}#{attempt + 1}")
                stop_reason = getattr(response, "stop_reason", "")
                if stop_reason == "max_tokens":
                    logger.warning(
                        "[generate_json:%s] hit max_tokens=%d, JSON 可能被截断；考虑调大 max_tokens",
                        label, max_tokens,
                    )
                # 用 prefill 时把开头的 "{" 拼回去；不用 prefill 则直接用原文
                raw_text = response.content[0].text
                text = ("{" + raw_text) if use_prefill else raw_text
            else:
                client = _get_async_openai_client()
                response = await client.with_options(timeout=_LLM_CALL_TIMEOUT_S).chat.completions.create(
                    model=model,
                    max_tokens=max_tokens,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    response_format={"type": "json_object"},
                )
                _record_usage(model, *_extract_openai_usage(response), label=f"{label}#{attempt + 1}")
                text = _extract_openai_text(response)

            parsed = _coerce_json(text)
            if parsed is not None:
                return parsed
            last_err = "JSON parse failed"
            # 把前 400 字符与末尾 200 字符落日志，便于定位是 prompt 跑偏还是被截断
            preview_head = text[:400].replace("\n", "\\n")
            preview_tail = text[-200:].replace("\n", "\\n") if len(text) > 400 else ""
            logger.warning(
                "[generate_json:%s] attempt %d 解析失败 | len=%d | head=%s | tail=%s",
                label, attempt + 1, len(text), preview_head, preview_tail,
            )
        except Exception as exc:  # noqa: BLE001 - 边界统一兜底
            last_err = f"{type(exc).__name__}: {exc}"
            logger.warning("[generate_json:%s] attempt %d failed: %s", label, attempt + 1, last_err)

    logger.error("[generate_json] giving up after %d attempts: %s", retries + 1, last_err)
    return None
