"""Abstract base class for all LLM providers.

Every provider (OpenAI, Anthropic, Ollama, etc.) must implement this interface.
The base class handles model resolution; subclasses handle provider-specific
serialization and API calls.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from phoenix.llm.types import LLMRequest, LLMResponse


class BaseProvider(ABC):
    """Abstract LLM provider.

    Subclasses must implement:
        _build_request()  — convert LLMRequest into provider-native format
        _send()           — call the provider API
        _build_response() — convert provider-native response into LLMResponse
    """

    def __init__(self, api_key: str, base_url: str, default_model: str) -> None:
        self.api_key = api_key
        self.base_url = base_url
        self.default_model = default_model

    # ------------------------------------------------------------------
    # Public API — the only methods callers should use
    # ------------------------------------------------------------------

    @abstractmethod
    def chat(self, request: LLMRequest) -> LLMResponse:
        """Send a request synchronously."""

    @abstractmethod
    async def achat(self, request: LLMRequest) -> LLMResponse:
        """Send a request asynchronously."""

    # ------------------------------------------------------------------
    # Shared helpers
    # ------------------------------------------------------------------

    def _resolve_model(self, request: LLMRequest) -> str:
        """Use request.model if set, otherwise fall back to provider default."""
        return request.model or self.default_model
