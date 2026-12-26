"""Anthropic provider implementation."""

from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from ..tracker import LLMTracker

from ..utils.logger import get_logger
from ._tracking import Call, Proxy, TrackedEndpoint, Usage, text_of

logger = get_logger(__name__)


class _AnthropicUsage(Usage):
    def _read_usage(self, usage: Any) -> None:
        if getattr(usage, "input_tokens", None) is not None:
            self.input_tokens = usage.input_tokens
        if getattr(usage, "output_tokens", None) is not None:
            self.output_tokens = usage.output_tokens

    def read_response(self, response: Any) -> None:
        self._read_usage(response.usage)
        self.output_complete = True

    def read_event(self, event: Any) -> bool:
        kind = getattr(event, "type", None)
        if kind == "message_start":
            self._read_usage(event.message.usage)
        elif kind == "content_block_delta":
            self.output_text += getattr(event.delta, "text", None) or ""
        elif kind == "message_delta":  # carries the final output count
            self._read_usage(event.usage)
            self.output_complete = True
        return True

    def read_snapshot(self, message: Any) -> None:
        """Read the message built up so far by ``messages.stream()``."""
        self._read_usage(message.usage)
        self.output_text = text_of(message.content)
        self.output_complete = message.stop_reason is not None


class _TrackedStreamManager(Proxy):
    """Tracks ``messages.stream()``, used as ``with`` or ``async with``."""

    def __init__(self, target: Any, call: Call):
        super().__init__(target)
        self._call = call
        self._stream: Any = None

    def __enter__(self) -> Any:
        try:
            self._stream = self._target.__enter__()
        except Exception as exc:
            self._call.fail(exc)
            raise
        return self._stream

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> Any:
        try:
            return self._target.__exit__(exc_type, exc, tb)
        finally:
            self._report(exc)

    async def __aenter__(self) -> Any:
        try:
            self._stream = await self._target.__aenter__()
        except Exception as exc:
            self._call.fail(exc)
            raise
        return self._stream

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> Any:
        try:
            return await self._target.__aexit__(exc_type, exc, tb)
        finally:
            self._report(exc)

    def _report(self, exc: Any) -> None:
        # An exception from the caller's own code is not a failed LLM call.
        if exc is not None and type(exc).__module__.split(".")[0] in ("anthropic", "httpx", "httpx2"):
            self._call.fail(exc)
            return
        try:
            self._call.usage.read_snapshot(self._stream.current_message_snapshot)
        except AssertionError:
            pass  # closed before the first event, so there is no snapshot
        except Exception as error:
            logger.error(f"Error reading LLM stream usage: {error}")
        self._call.finish()


class _Messages(TrackedEndpoint):
    provider = "anthropic"
    usage_class = _AnthropicUsage

    def stream(self, **kwargs: Any) -> Any:
        """Tracked ``messages.stream()``."""
        return _TrackedStreamManager(self._target.stream(**kwargs), self._new_call(kwargs))


class _WrappedAnthropic(Proxy):
    def __init__(self, target: Any, tracker: "LLMTracker"):
        super().__init__(target)
        self.messages = _Messages(target.messages, tracker)


class AnthropicProvider:
    """Wrapper for Anthropic and AsyncAnthropic clients with tracking."""

    def __init__(self, client: Any, tracker: "LLMTracker"):
        self.client = client
        self.tracker = tracker

    def get_wrapped_client(self) -> Any:
        """Return a client that behaves the same, with messages tracked."""
        return _WrappedAnthropic(self.client, self.tracker)
