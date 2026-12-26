"""
Core tracking functionality for LLM API calls.
"""

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional
import httpx
from .utils.background import EXIT_TIMEOUT, REQUEST_TIMEOUT, BackgroundSender
from .utils.logger import get_logger

logger = get_logger(__name__)


class LLMTracker:
    """
    Main tracker class that wraps LLM API clients and logs usage.

    Usage:
        tracker = LLMTracker(api_key="your-key")
        client = tracker.wrap(OpenAI())
        response = client.chat.completions.create(...)
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_url: str = "http://localhost:8000",
        project_name: str = "default",
        environment: str = "development",
        enabled: bool = True,
    ):
        """
        Initialize the LLM tracker.

        Args:
            api_key: API key for the tracking backend (optional for self-hosted)
            api_url: URL of the tracking API backend
            project_name: Name of your project
            environment: Environment (development, staging, production)
            enabled: Whether tracking is enabled (useful for disabling in tests)
        """
        self.api_key = api_key
        self.api_url = api_url.rstrip("/")
        self.project_name = project_name
        self.environment = environment
        self.enabled = enabled
        self._sender = BackgroundSender()

        logger.info(
            f"LLMTracker initialized: project={project_name}, env={environment}, "
            f"enabled={enabled}"
        )

    def wrap(self, client: Any, provider: str = "auto") -> Any:
        """
        Wrap an LLM client to enable tracking.

        Args:
            client: The LLM client to wrap (OpenAI, Anthropic, etc.)
            provider: Provider name ('openai', 'anthropic', or 'auto' to detect)

        Returns:
            Wrapped client with tracking enabled
        """
        if not self.enabled:
            return client

        # Auto-detect provider
        if provider == "auto":
            provider = self._detect_provider(client)

        if provider == "openai":
            return self._wrap_openai(client)
        elif provider == "anthropic":
            return self._wrap_anthropic(client)
        else:
            logger.warning(f"Unknown provider: {provider}. Returning unwrapped client.")
            return client

    def _detect_provider(self, client: Any) -> str:
        """Detect the LLM provider based on the client type."""
        class_name = client.__class__.__name__.lower()

        if "openai" in class_name:
            return "openai"
        elif "anthropic" in class_name:
            return "anthropic"
        else:
            logger.warning(f"Could not detect provider from class: {client.__class__.__name__}")
            return "unknown"

    def _wrap_openai(self, client: Any) -> Any:
        """Wrap OpenAI client."""
        from .providers.openai_provider import OpenAIProvider
        return OpenAIProvider(client, self).get_wrapped_client()

    def _wrap_anthropic(self, client: Any) -> Any:
        """Wrap Anthropic client."""
        from .providers.anthropic_provider import AnthropicProvider
        return AnthropicProvider(client, self).get_wrapped_client()

    async def log_llm_call(
        self,
        provider: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        cost: float,
        latency_ms: float,
        status: str = "success",
        error_message: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Log an LLM API call to the backend, and wait until it has been sent.

        Wrapped clients do this for you. Use it for calls made some other way.

        Args:
            provider: Provider name (openai, anthropic, etc.)
            model: Model name (gpt-4, claude-3-opus, etc.)
            input_tokens: Number of input tokens
            output_tokens: Number of output tokens
            cost: Cost in USD
            latency_ms: Latency in milliseconds
            status: Call status (success, error)
            error_message: Error message if status is error
            metadata: Additional metadata (endpoint, user_id, etc.)
        """
        if not self.enabled:
            return

        self.record(lambda: {
            "provider": provider,
            "model": model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost": cost,
            "latency_ms": latency_ms,
            "status": status,
            "error_message": error_message,
            "metadata": metadata or {},
        })
        await asyncio.to_thread(self.flush)

    def record(self, fields: Callable[[], Dict[str, Any]]) -> None:
        """Queue a call for sending and return at once.

        ``fields`` is called later, on the background thread.
        """
        if not self.enabled:
            return

        call_id = str(uuid.uuid4())
        timestamp = datetime.now(timezone.utc).isoformat()

        def send(client: httpx.Client) -> None:
            payload = fields()
            payload.update(
                call_id=call_id,
                timestamp=timestamp,
                project_name=self.project_name,
                environment=self.environment,
                total_tokens=payload["input_tokens"] + payload["output_tokens"],
            )
            response = client.post(
                f"{self.api_url}/api/v1/logs", json=payload, headers=self._headers()
            )
            if response.status_code not in (200, 201):
                logger.error(
                    f"Failed to log LLM call: {response.status_code} - {response.text}"
                )

        self._sender.submit(send)

    def flush(self, timeout: float = EXIT_TIMEOUT) -> bool:
        """Wait until queued calls are sent. Returns False if it timed out.

        This also happens by itself when the program exits normally.
        """
        return self._sender.flush(timeout)

    def _headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}

    async def get_stats(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """
        Get usage statistics from the backend.

        Args:
            start_date: Start date for stats (optional)
            end_date: End date for stats (optional)

        Returns:
            Dictionary with usage statistics
        """
        await asyncio.to_thread(self.flush)  # include calls made just before this

        params = {
            "project_name": self.project_name,
            "environment": self.environment,
        }

        if start_date:
            params["start_date"] = start_date.isoformat()
        if end_date:
            params["end_date"] = end_date.isoformat()

        try:
            async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
                response = await client.get(
                    f"{self.api_url}/api/v1/stats",
                    params=params,
                    headers=self._headers(),
                )

            if response.status_code == 200:
                return response.json()
            else:
                logger.error(f"Failed to get stats: {response.status_code} - {response.text}")
                return {}
        except Exception as e:
            logger.error(f"Error getting stats: {e}")
            return {}

    async def close(self) -> None:
        """Wait until queued calls are sent."""
        await asyncio.to_thread(self.flush)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.flush()
