"""Helpers for running async logging work without blocking the caller."""

import asyncio
import threading
from typing import Coroutine

from .logger import get_logger

logger = get_logger(__name__)


def log_in_background(coro: Coroutine) -> None:
    """
    Schedule an async coroutine to run without blocking the caller.

    Works from both synchronous and asynchronous call sites:
    - If an event loop is already running, the coroutine is scheduled on it.
    - Otherwise a short-lived background thread runs it to completion.

    This keeps tracking strictly fire-and-forget so a logging failure can
    never break the user's actual LLM call.
    """
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop is not None:
        # We're inside an event loop (e.g. an async web handler) — schedule it.
        loop.create_task(_safe(coro))
        return

    # No running loop (typical synchronous usage) — run in a daemon thread.
    def _run() -> None:
        try:
            asyncio.run(_safe(coro))
        except Exception as exc:  # pragma: no cover - defensive
            logger.error(f"Background logging thread failed: {exc}")

    threading.Thread(target=_run, daemon=True).start()


async def _safe(coro: Coroutine) -> None:
    """Await a coroutine, swallowing (but logging) any error."""
    try:
        await coro
    except Exception as exc:  # pragma: no cover - defensive
        logger.error(f"Error while logging LLM call in background: {exc}")
