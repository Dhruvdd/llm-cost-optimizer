"""Send tracking data from a background thread, without blocking the caller."""

import atexit
import os
import queue
import threading
from typing import Any, Callable, Optional

import httpx

from .logger import get_logger

logger = get_logger(__name__)

REQUEST_TIMEOUT = 5.0  # seconds per request to the tracking backend
EXIT_TIMEOUT = 5.0  # longest time program exit can be held up by unsent calls
MAX_PENDING = 10_000  # drop calls beyond this instead of using unbounded memory


class BackgroundSender:
    """
    Runs jobs in order on one daemon thread that owns one HTTP client.

    The thread starts on first use. Jobs still queued when the program ends are
    given up to ``EXIT_TIMEOUT`` seconds to finish, so short scripts are tracked.
    """

    def __init__(self) -> None:
        self._exit_hook_registered = False
        self._reset()

    def _reset(self) -> None:
        self._pid = os.getpid()
        self._lock = threading.RLock()
        # SimpleQueue.put is safe to call from __del__, unlike Queue.put.
        self._queue: "queue.SimpleQueue[Any]" = queue.SimpleQueue()
        self._thread: Optional[threading.Thread] = None

    def submit(self, job: Callable[[httpx.Client], None]) -> None:
        """Queue a job. It is called with the HTTP client on the background thread."""
        if os.getpid() != self._pid:
            # Forked worker (e.g. gunicorn): threads are not copied, and queued
            # jobs belong to the parent, so start clean.
            self._reset()
        if self._queue.qsize() >= MAX_PENDING:
            logger.warning("Too many unsent LLM calls; dropping one.")
            return
        self._queue.put(job)
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._run, name="llm-cost-optimizer", daemon=True
                )
                self._thread.start()
            if not self._exit_hook_registered:
                atexit.register(self.flush)
                self._exit_hook_registered = True

    def flush(self, timeout: float = EXIT_TIMEOUT) -> bool:
        """Wait for everything queued so far. Returns False if it timed out."""
        if os.getpid() != self._pid or self._thread is None or not self._thread.is_alive():
            return True
        done = threading.Event()
        self._queue.put(done)
        return done.wait(timeout)

    def _run(self) -> None:
        with httpx.Client(timeout=REQUEST_TIMEOUT) as client:
            while True:
                job = self._queue.get()
                if isinstance(job, threading.Event):
                    job.set()
                    continue
                try:
                    job(client)
                except Exception as exc:
                    logger.error(f"Error logging LLM call: {exc}")
