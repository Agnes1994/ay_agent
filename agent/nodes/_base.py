"""节点公共基础设施：统一错误捕获装饰器。"""

from __future__ import annotations

import functools
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

logger = logging.getLogger(__name__)


def node_safe(name: str, defaults: dict[str, Any] | None = None) -> Callable:
    """异步节点装饰器：捕获异常 → 写入 state["errors"] → 返回安全默认值。

    Args:
        name: 节点名称，用于错误标记和日志。
        defaults: 异常时返回的最小可用 dict（如 {"pubmed_results": []}），
                  保证 graph 后续节点不会因为缺字段崩溃。
    """

    safe_defaults = defaults or {}

    def decorator(func: Callable[..., Awaitable[dict]]) -> Callable[..., Awaitable[dict]]:
        @functools.wraps(func)
        async def wrapper(state, *args, **kwargs) -> dict:
            t0 = time.time()
            try:
                logger.info("[node:%s] start", name)
                result = await func(state, *args, **kwargs)
                logger.info("[node:%s] done in %.2fs", name, time.time() - t0)
                return result if isinstance(result, dict) else {}
            except Exception as exc:  # noqa: BLE001 - 节点边界统一兜底
                logger.exception("[node:%s] failed: %s", name, exc)
                msg = f"[{name}] {type(exc).__name__}: {exc}"
                return {**safe_defaults, "errors": [msg]}

        return wrapper

    return decorator
