"""Helper to run async functions safely inside Streamlit."""

import asyncio
import queue
import threading


def run_async(coro):
    """Run an async coroutine from sync context, safe for Streamlit."""
    # Always create a fresh event loop in a new thread to avoid conflicts
    result = [None]
    exception = [None]

    def _run():
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                result[0] = loop.run_until_complete(coro)
            finally:
                loop.close()
        except Exception as e:
            exception[0] = e

    thread = threading.Thread(target=_run)
    thread.start()
    thread.join(timeout=300)

    if thread.is_alive():
        raise TimeoutError("Agent timed out after 300 seconds")
    if exception[0]:
        raise exception[0]
    if result[0] is None:
        raise RuntimeError("Agent returned no result")
    return result[0]


_SENTINEL = object()


def iter_async(async_gen, timeout: int = 600):
    """在后台线程消费 async generator，把每个 item 通过 queue 推回同步调用方。

    用于 Streamlit 中边跑 LangGraph astream_events 边渲染进度。
    """
    q: queue.Queue = queue.Queue()
    exc_box: list[BaseException] = []

    def _run() -> None:
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                async def _drain():
                    async for item in async_gen:
                        q.put(item)
                loop.run_until_complete(_drain())
            finally:
                loop.close()
        except BaseException as exc:  # noqa: BLE001
            exc_box.append(exc)
        finally:
            q.put(_SENTINEL)

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()

    while True:
        try:
            item = q.get(timeout=timeout)
        except queue.Empty:
            raise TimeoutError(f"Async iterator timed out after {timeout}s")
        if item is _SENTINEL:
            break
        yield item

    if exc_box:
        raise exc_box[0]
