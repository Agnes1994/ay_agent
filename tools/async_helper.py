"""Helper to run async functions safely inside Streamlit."""

import asyncio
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
