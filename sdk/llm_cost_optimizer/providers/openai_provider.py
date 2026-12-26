"""OpenAI provider implementation."""

from typing import Any, Dict, TYPE_CHECKING
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from ..tracker import LLMTracker

from ..utils.token_counter import count_tokens
from ._tracking import Call, Proxy, TrackedEndpoint, Usage


class _OpenAIUsage(Usage):
    hide_usage_chunk = False

    def _read_usage(self, item: Any) -> bool:
        usage = getattr(item, "usage", None)
        if usage is None:
            return False
        self.input_tokens = usage.prompt_tokens
        self.output_tokens = usage.completion_tokens
        self.output_complete = True
        return True

    def read_response(self, response: Any) -> None:
        self._read_usage(response)

    def read_event(self, event: Any) -> bool:
        has_usage = self._read_usage(event)
        choices = getattr(event, "choices", None) or []
        for choice in choices:
            self.output_text += getattr(choice.delta, "content", None) or ""
        # We asked for this extra chunk, so callers reading choices[0] must not see it.
        return not (self.hide_usage_chunk and has_usage and not choices)

    def estimate(self, text: str, model: str) -> int:
        try:
            return count_tokens(text, model)
        except Exception:  # e.g. offline, so tiktoken cannot fetch its vocabulary
            return super().estimate(text, model)


class _Completions(TrackedEndpoint):
    provider = "openai"
    usage_class = _OpenAIUsage

    def __init__(self, target: Any, tracker: "LLMTracker", is_openai_api: bool):
        super().__init__(target, tracker)
        self._is_openai_api = is_openai_api

    def _prepare(self, call: Call, kwargs: Dict[str, Any]) -> Dict[str, Any]:
        """Ask OpenAI to report usage for streams, which it leaves out by default.

        Other OpenAI-compatible servers may reject the option, so there we only
        estimate.
        """
        if kwargs.get("stream") is not True or not self._is_openai_api:
            return kwargs
        options = kwargs.get("stream_options")
        options = dict(options) if isinstance(options, dict) else {}
        if options.get("include_usage"):
            return kwargs
        call.usage.hide_usage_chunk = True
        return {**kwargs, "stream_options": {**options, "include_usage": True}}


class _Chat(Proxy):
    def __init__(self, target: Any, tracker: "LLMTracker", is_openai_api: bool):
        super().__init__(target)
        self.completions = _Completions(target.completions, tracker, is_openai_api)


class _WrappedOpenAI(Proxy):
    def __init__(self, target: Any, tracker: "LLMTracker"):
        super().__init__(target)
        host = urlsplit(str(getattr(target, "base_url", ""))).hostname or ""
        self.chat = _Chat(target.chat, tracker, host.endswith(".openai.com"))


class OpenAIProvider:
    """Wrapper for OpenAI and AsyncOpenAI clients with tracking."""

    def __init__(self, client: Any, tracker: "LLMTracker"):
        self.client = client
        self.tracker = tracker

    def get_wrapped_client(self) -> Any:
        """Return a client that behaves the same, with chat completions tracked."""
        return _WrappedOpenAI(self.client, self.tracker)
