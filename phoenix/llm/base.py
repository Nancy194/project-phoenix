"""Abstract base class for all LLM providers.

Provides:
- Contract: chat() / achat() / chat_stream() / achat_stream()
- Shared logic: model resolution, retry with exponential backoff (sync + async)
"""

from __future__ import annotations

import asyncio
import logging
import time
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Iterator
from typing import Awaitable, Callable

from phoenix.llm.types import LLMRequest, LLMResponse, StreamChunk

logger = logging.getLogger(__name__)


class BaseProvider(ABC):
    """Abstract LLM provider with built-in retry support."""

    RETRYABLE = "retryable"
    FATAL = "fatal"

    def __init__(
        self,
        api_key: str,
        base_url: str,
        default_model: str,
        max_retries: int = 3,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url
        self.default_model = default_model
        self.max_retries = max_retries

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @abstractmethod
    def chat(self, request: LLMRequest) -> LLMResponse:
        """Send a request synchronously."""

    @abstractmethod
    async def achat(self, request: LLMRequest) -> LLMResponse:
        """Send a request asynchronously."""

    @abstractmethod
    def chat_stream(self, request: LLMRequest) -> Iterator[StreamChunk]:
        """Send a request and yield response chunks as they arrive."""

    @abstractmethod
    async def achat_stream(self, request: LLMRequest) -> AsyncIterator[StreamChunk]:
        """Async version of chat_stream."""

    # ------------------------------------------------------------------
    # Shared helpers
    # ------------------------------------------------------------------

    def _resolve_model(self, request: LLMRequest) -> str:
        """Use request.model if set, otherwise fall back to provider default."""
        return request.model or self.default_model

    # ------------------------------------------------------------------
    # Retry
    # ------------------------------------------------------------------

    def _classify_error(self, error: Exception) -> str:
        """Map a provider SDK exception to RETRYABLE or FATAL.

        Subclasses override this to handle their provider's exception types.
        Default: all errors are FATAL (fail immediately).
        """
        return self.FATAL

    def _call_with_retry(self, fn: Callable[[], LLMResponse]) -> LLMResponse:
        """Call fn, retrying RETRYABLE errors with exponential backoff.

        Args:
            fn: A callable that performs the API call and returns LLMResponse.

        Returns:
            LLMResponse if successful.

        Raises:
            The last error if all retries are exhausted.
        """
        last_error: Exception | None = None

        for attempt in range(self.max_retries):
            try:
                return fn()
            except Exception as exc:
                last_error = exc
                classification = self._classify_error(exc)

                if classification == self.FATAL or attempt == self.max_retries - 1:
                    raise

                wait = 2**attempt  # 1s, 2s, 4s, ...
                logger.warning(
                    "Retry %d/%d after %.1fs: %s",
                    attempt + 1,
                    self.max_retries,
                    wait,
                    exc,
                )
                time.sleep(wait)

        # Should not reach here, but pyright needs it
        raise last_error  # type: ignore[misc]

    async def _acall_with_retry(self, afn: Callable[[], Awaitable[LLMResponse]]) -> LLMResponse:
        """Async version of _call_with_retry."""
        last_error: Exception | None = None

        for attempt in range(self.max_retries):
            try:
                return await afn()
            except Exception as exc:
                last_error = exc
                classification = self._classify_error(exc)

                if classification == self.FATAL or attempt == self.max_retries - 1:
                    raise

                wait = 2**attempt
                logger.warning(
                    "Retry %d/%d after %.1fs: %s",
                    attempt + 1,
                    self.max_retries,
                    wait,
                    exc,
                )
                await asyncio.sleep(wait)

        raise last_error  # type: ignore[misc]
