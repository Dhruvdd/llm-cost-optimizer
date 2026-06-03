"""Anthropic provider implementation."""

import time
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from ..tracker import LLMTracker

from ..utils.pricing import calculate_cost
from ..utils.token_counter import estimate_anthropic_tokens
from ..utils.background import log_in_background
from ..utils.logger import get_logger

logger = get_logger(__name__)


class AnthropicProvider:
    """Wrapper for Anthropic API client with tracking."""

    def __init__(self, client: Any, tracker: "LLMTracker"):
        """
        Initialize Anthropic provider.

        Args:
            client: Anthropic client instance
            tracker: LLMTracker instance
        """
        self.client = client
        self.tracker = tracker

    def get_wrapped_client(self) -> Any:
        """
        Return a wrapped client with tracking enabled.

        Returns:
            Wrapped Anthropic client
        """

        class WrappedAnthropic:
            def __init__(wrapper_self, original_client, provider_instance):
                wrapper_self._original = original_client
                wrapper_self._provider = provider_instance

            def __getattr__(wrapper_self, name):
                attr = getattr(wrapper_self._original, name)

                # Wrap the messages endpoint
                if name == "messages":
                    return wrapper_self._wrap_messages(attr)

                return attr

            def _wrap_messages(wrapper_self, messages_obj):
                """Wrap the messages object to intercept API calls."""

                class WrappedMessages:
                    def __init__(inner_self, original_messages):
                        inner_self._original = original_messages

                    def create(inner_self, **kwargs):
                        """Tracked create method."""
                        start_time = time.time()
                        model = kwargs.get("model", "unknown")
                        messages = kwargs.get("messages", [])

                        try:
                            # Make the actual API call
                            response = inner_self._original.create(**kwargs)

                            # Calculate metrics
                            latency_ms = (time.time() - start_time) * 1000

                            # Extract token usage from response
                            if hasattr(response, "usage"):
                                input_tokens = response.usage.input_tokens
                                output_tokens = response.usage.output_tokens
                            else:
                                # Fallback to estimation
                                input_text = " ".join([m.get("content", "") for m in messages])
                                input_tokens = estimate_anthropic_tokens(input_text)
                                output_tokens = 0

                            # Calculate cost
                            cost = calculate_cost(
                                "anthropic", model, input_tokens, output_tokens
                            )

                            # Log to backend (fire-and-forget)
                            log_in_background(
                                wrapper_self._provider.tracker.log_llm_call(
                                    provider="anthropic",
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
                                        "top_k": kwargs.get("top_k"),
                                    },
                                )
                            )

                            return response

                        except Exception as e:
                            latency_ms = (time.time() - start_time) * 1000

                            # Log error (fire-and-forget)
                            log_in_background(
                                wrapper_self._provider.tracker.log_llm_call(
                                    provider="anthropic",
                                    model=model,
                                    input_tokens=0,
                                    output_tokens=0,
                                    cost=0.0,
                                    latency_ms=latency_ms,
                                    status="error",
                                    error_message=str(e),
                                )
                            )

                            raise

                    async def acreate(inner_self, **kwargs):
                        """Tracked async create method."""
                        start_time = time.time()
                        model = kwargs.get("model", "unknown")
                        messages = kwargs.get("messages", [])

                        try:
                            # Make the actual API call
                            response = await inner_self._original.create(**kwargs)

                            # Calculate metrics
                            latency_ms = (time.time() - start_time) * 1000

                            # Extract token usage
                            if hasattr(response, "usage"):
                                input_tokens = response.usage.input_tokens
                                output_tokens = response.usage.output_tokens
                            else:
                                input_text = " ".join([m.get("content", "") for m in messages])
                                input_tokens = estimate_anthropic_tokens(input_text)
                                output_tokens = 0

                            # Calculate cost
                            cost = calculate_cost(
                                "anthropic", model, input_tokens, output_tokens
                            )

                            # Log to backend
                            await wrapper_self._provider.tracker.log_llm_call(
                                provider="anthropic",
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
                                    "top_k": kwargs.get("top_k"),
                                },
                            )

                            return response

                        except Exception as e:
                            latency_ms = (time.time() - start_time) * 1000

                            await wrapper_self._provider.tracker.log_llm_call(
                                provider="anthropic",
                                model=model,
                                input_tokens=0,
                                output_tokens=0,
                                cost=0.0,
                                latency_ms=latency_ms,
                                status="error",
                                error_message=str(e),
                            )

                            raise

                    def __getattr__(inner_self, name):
                        return getattr(inner_self._original, name)

                return WrappedMessages(messages_obj)

        return WrappedAnthropic(self.client, self)
