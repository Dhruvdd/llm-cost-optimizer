"""Tracking shared by all providers.

Every call style (sync, async, streamed, async streamed) goes through
``TrackedEndpoint``. The rule throughout: errors from the provider reach the
caller unchanged, and errors in the tracking code never do.
"""

import inspect
import time
from typing import Any, Dict, Optional, Tuple, TYPE_CHECKING

if TYPE_CHECKING:
    from ..tracker import LLMTracker

from ..utils.logger import get_logger
from ..utils.pricing import calculate_cost

logger = get_logger(__name__)


def text_of(content: Any) -> str:
    """Collect the text in message content, which may be a string or nested blocks."""
    if isinstance(content, str):
        return content
    if isinstance(content, (list, tuple)):
        return " ".join(filter(None, (text_of(item) for item in content)))
    if isinstance(content, dict):
        return text_of(content.get("text") or content.get("content"))
    return text_of(getattr(content, "text", None)) if hasattr(content, "text") else ""


class Usage:
    """Token usage gathered from a response or a stream. Providers subclass this."""

    def __init__(self) -> None:
        self.input_tokens: Optional[int] = None
        self.output_tokens: Optional[int] = None
        self.output_complete = False  # False while a stream's final count is unknown
        self.output_text = ""

    def read_response(self, response: Any) -> None:
        raise NotImplementedError

    def read_event(self, event: Any) -> bool:
        """Read one stream event. Return False to hide it from the caller."""
        raise NotImplementedError

    def estimate(self, text: str, model: str) -> int:
        return len(text) // 4


class Call:
    """One LLM call. Reports itself to the tracker exactly once."""

    def __init__(self, tracker: "LLMTracker", provider: str, usage: Usage, kwargs: Dict[str, Any]):
        self.tracker = tracker
        self.provider = provider
        self.usage = usage
        self.model = str(kwargs.get("model", "unknown"))
        messages = kwargs.get("messages")
        # Copy now: callers often append to the same list for the next turn.
        # Anything that is not a list may be a one-shot iterator, so leave it alone.
        self.prompt = [kwargs.get("system"), *(messages if isinstance(messages, (list, tuple)) else ())]
        self.metadata = {
            key: kwargs[key]
            for key in ("temperature", "max_tokens", "top_p", "top_k")
            if isinstance(kwargs.get(key), (int, float))
        }
        self.start = time.perf_counter()
        self.reported = False

    def finish(self) -> None:
        self._report("success", None)

    def fail(self, exc: BaseException) -> None:
        self._report("error", str(exc))

    def _report(self, status: str, error_message: Optional[str]) -> None:
        if self.reported:
            return
        self.reported = True
        try:
            latency_ms = (time.perf_counter() - self.start) * 1000

            def fields() -> Dict[str, Any]:
                # Runs on the background thread, as estimating tokens can be slow.
                input_tokens, output_tokens, estimated = (
                    self._tokens() if status == "success" else (0, 0, False)
                )
                metadata = dict(self.metadata)
                if estimated:
                    metadata["tokens_estimated"] = True
                return {
                    "provider": self.provider,
                    "model": self.model,
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "cost": calculate_cost(self.provider, self.model, input_tokens, output_tokens),
                    "latency_ms": latency_ms,
                    "status": status,
                    "error_message": error_message,
                    "metadata": metadata,
                }

            self.tracker.record(fields)
        except Exception as exc:
            logger.error(f"Error tracking LLM call: {exc}")

    def _tokens(self) -> Tuple[int, int, bool]:
        """Return (input, output, estimated), estimating what was not reported."""
        usage = self.usage
        input_tokens, output_tokens = usage.input_tokens, usage.output_tokens
        estimated = input_tokens is None or not usage.output_complete
        if input_tokens is None:
            input_tokens = usage.estimate(text_of(self.prompt), self.model)
        if not usage.output_complete:
            output_tokens = max(output_tokens or 0, usage.estimate(usage.output_text, self.model))
        return input_tokens, output_tokens or 0, estimated


class Proxy:
    """Passes everything it does not override through to the wrapped object."""

    def __init__(self, target: Any):
        self._target = target

    def __getattr__(self, name: str) -> Any:
        if name == "_target":  # not set yet, so avoid recursing
            raise AttributeError(name)
        return getattr(self._target, name)


class _StreamBase(Proxy):
    def __init__(self, stream: Any, call: Call):
        super().__init__(stream)
        self._call = call

    def _keep(self, event: Any) -> bool:
        try:
            return self._call.usage.read_event(event)
        except Exception as exc:
            logger.error(f"Error reading LLM stream usage: {exc}")
            return True

    def __del__(self) -> None:
        # The caller stopped reading early and never closed the stream.
        try:
            self._call.finish()
        except Exception:
            pass


class TrackedStream(_StreamBase):
    """A provider stream that reports the call once the stream ends."""

    def __iter__(self) -> "TrackedStream":
        return self

    def __next__(self) -> Any:
        while True:
            try:
                event = next(self._target)
            except StopIteration:
                self._call.finish()
                raise
            except Exception as exc:
                self._call.fail(exc)
                raise
            if self._keep(event):
                return event

    def __enter__(self) -> "TrackedStream":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    def close(self) -> None:
        try:
            self._target.close()
        finally:
            self._call.finish()


class TrackedAsyncStream(_StreamBase):
    """Async version of ``TrackedStream``."""

    def __aiter__(self) -> "TrackedAsyncStream":
        return self

    async def __anext__(self) -> Any:
        while True:
            try:
                event = await self._target.__anext__()
            except StopAsyncIteration:
                self._call.finish()
                raise
            except Exception as exc:
                self._call.fail(exc)
                raise
            if self._keep(event):
                return event

    async def __aenter__(self) -> "TrackedAsyncStream":
        return self

    async def __aexit__(self, *exc_info: Any) -> None:
        await self.close()

    async def close(self) -> None:
        try:
            await self._target.close()
        finally:
            self._call.finish()


class TrackedEndpoint(Proxy):
    """Wraps an object whose ``create`` method makes an LLM call."""

    provider = ""
    usage_class = Usage

    def __init__(self, target: Any, tracker: "LLMTracker"):
        super().__init__(target)
        self._tracker = tracker

    def _new_call(self, kwargs: Dict[str, Any]) -> Call:
        return Call(self._tracker, self.provider, self.usage_class(), kwargs)

    def _prepare(self, call: Call, kwargs: Dict[str, Any]) -> Dict[str, Any]:
        """Adjust the request before it is sent. Must not modify ``kwargs``."""
        return kwargs

    def create(self, **kwargs: Any) -> Any:
        """Tracked ``create``. Returns an awaitable if the client is async."""
        call = self._new_call(kwargs)
        streamed = kwargs.get("stream") is True
        try:
            result = self._target.create(**self._prepare(call, kwargs))
        except Exception as exc:
            call.fail(exc)
            raise
        if inspect.isawaitable(result):
            return self._create_async(call, result, streamed)
        return self._track_result(call, result, TrackedStream if streamed else None)

    async def _create_async(self, call: Call, pending: Any, streamed: bool) -> Any:
        call.start = time.perf_counter()
        try:
            result = await pending
        except Exception as exc:
            call.fail(exc)
            raise
        return self._track_result(call, result, TrackedAsyncStream if streamed else None)

    async def acreate(self, **kwargs: Any) -> Any:
        """Kept for existing users: the same as ``await client...create()``."""
        result = self.create(**kwargs)
        return await result if inspect.isawaitable(result) else result

    @staticmethod
    def _track_result(call: Call, result: Any, stream_class: Any) -> Any:
        if stream_class is not None:
            return stream_class(result, call)
        try:
            call.usage.read_response(result)
        except Exception as exc:
            logger.error(f"Error reading LLM usage: {exc}")
        call.finish()
        return result
