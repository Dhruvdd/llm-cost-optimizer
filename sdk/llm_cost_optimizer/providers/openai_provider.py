"""OpenAI provider implementation."""

import time
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from ..tracker import LLMTracker

from ..utils.pricing import calculate_cost
from ..utils.token_counter import count_message_tokens
from ..utils.background import log_in_background
from ..utils.logger import get_logger

logger = get_logger(__name__)


class OpenAIProvider:
    """Wrapper for OpenAI API client with tracking."""

    def __init__(self, client: Any, tracker: "LLMTracker"):
        """
        Initialize OpenAI provider.

        Args:
            client: OpenAI client instance
            tracker: LLMTracker instance
        """
        self.client = client
        self.tracker = tracker

    def get_wrapped_client(self) -> Any:
        """
        Return a wrapped client with tracking enabled.

        Returns:
            Wrapped OpenAI client
        """
        # Create a wrapper class that intercepts API calls
        class WrappedOpenAI:
            def __init__(wrapper_self, original_client, provider_instance):
                wrapper_self._original = original_client
                wrapper_self._provider = provider_instance

            def __getattr__(wrapper_self, name):
                attr = getattr(wrapper_self._original, name)

                # Wrap the chat completions specifically
                if name == "chat":
                    return wrapper_self._wrap_chat(attr)

                return attr

            def _wrap_chat(wrapper_self, chat_obj):
                """Wrap the chat object to intercept completions."""

                class WrappedChat:
                    def __init__(inner_self, original_chat):
                        inner_self._original = original_chat

                    def __getattr__(inner_self, name):
                        attr = getattr(inner_self._original, name)

                        if name == "completions":
                            return inner_self._wrap_completions(attr)

                        return attr

                    def _wrap_completions(inner_self, completions_obj):
                        """Wrap completions to track API calls."""

                        class WrappedCompletions:
                            def __init__(comp_self, original_completions):
                                comp_self._original = original_completions

                            def create(comp_self, **kwargs):
                                """Tracked create method."""
                                start_time = time.time()
                                model = kwargs.get("model", "unknown")
                                messages = kwargs.get("messages", [])

                                try:
                                    # Make the actual API call
                                    response = comp_self._original.create(**kwargs)

                                    # Calculate metrics
                                    latency_ms = (time.time() - start_time) * 1000

                                    # Extract token usage from response
                                    if hasattr(response, "usage"):
                                        input_tokens = response.usage.prompt_tokens
                                        output_tokens = response.usage.completion_tokens
                                    else:
                                        # Fallback to estimation
                                        input_tokens = count_message_tokens(messages, model)
                                        output_tokens = 0

                                    # Calculate cost
                                    cost = calculate_cost(
                                        "openai", model, input_tokens, output_tokens
                                    )

                                    # Log to backend (fire-and-forget)
                                    log_in_background(
                                        wrapper_self._provider.tracker.log_llm_call(
                                            provider="openai",
                                            model=model,
                                            input_tokens=input_tokens,
                                            output_tokens=output_tokens,
                                            cost=cost,
                                            latency_ms=latency_ms,
                                            status="success",
                                            metadata={
                                                "temperature": kwargs.get("temperature"),
                                                "max_tokens": kwargs.get("max_tokens"),
                                                "top_p": kwargs.get("top_p"),
                                            },
                                        )
                                    )

                                    return response

                                except Exception as e:
                                    latency_ms = (time.time() - start_time) * 1000

                                    # Log error (fire-and-forget)
                                    log_in_background(
                                        wrapper_self._provider.tracker.log_llm_call(
                                            provider="openai",
                                            model=model,
                                            input_tokens=0,
                                            output_tokens=0,
                                            cost=0.0,
                                            latency_ms=latency_ms,
                                            status="error",
                                            error_message=str(e),
                                        )
                                    )

                                    # Re-raise the original exception
                                    raise

                            async def acreate(comp_self, **kwargs):
                                """Tracked async create method."""
                                start_time = time.time()
                                model = kwargs.get("model", "unknown")
                                messages = kwargs.get("messages", [])

                                try:
                                    # Make the actual API call
                                    response = await comp_self._original.create(**kwargs)

                                    # Calculate metrics
                                    latency_ms = (time.time() - start_time) * 1000

                                    # Extract token usage
                                    if hasattr(response, "usage"):
                                        input_tokens = response.usage.prompt_tokens
                                        output_tokens = response.usage.completion_tokens
                                    else:
                                        input_tokens = count_message_tokens(messages, model)
                                        output_tokens = 0

                                    # Calculate cost
                                    cost = calculate_cost(
                                        "openai", model, input_tokens, output_tokens
                                    )

                                    # Log to backend
                                    await wrapper_self._provider.tracker.log_llm_call(
                                        provider="openai",
                                        model=model,
                                        input_tokens=input_tokens,
                                        output_tokens=output_tokens,
                                        cost=cost,
                                        latency_ms=latency_ms,
                                        status="success",
                                        metadata={
                                            "temperature": kwargs.get("temperature"),
                                            "max_tokens": kwargs.get("max_tokens"),
                                            "top_p": kwargs.get("top_p"),
                                        },
                                    )

                                    return response

                                except Exception as e:
                                    latency_ms = (time.time() - start_time) * 1000

                                    await wrapper_self._provider.tracker.log_llm_call(
                                        provider="openai",
                                        model=model,
                                        input_tokens=0,
                                        output_tokens=0,
                                        cost=0.0,
                                        latency_ms=latency_ms,
                                        status="error",
                                        error_message=str(e),
                                    )

                                    raise

                            def __getattr__(comp_self, name):
                                return getattr(comp_self._original, name)

                        return WrappedCompletions(completions_obj)

                return WrappedChat(chat_obj)

        return WrappedOpenAI(self.client, self)
