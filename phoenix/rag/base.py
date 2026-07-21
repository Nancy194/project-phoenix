"""Abstract base class for embedding providers."""

from __future__ import annotations

from abc import ABC, abstractmethod

from phoenix.rag.types import EmbeddingResult


class EmbeddingProvider(ABC):
    """Contract for all embedding providers."""

    def __init__(self, api_key: str, base_url: str, default_model: str) -> None:
        self.api_key = api_key
        self.base_url = base_url
        self.default_model = default_model

    @abstractmethod
    def embed(self, texts: str | list[str], model: str | None = None) -> EmbeddingResult:
        """Convert text(s) to embedding vectors."""

    @abstractmethod
    async def aembed(self, texts: str | list[str], model: str | None = None) -> EmbeddingResult:
        """Async version of embed()."""
