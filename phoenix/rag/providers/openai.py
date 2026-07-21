"""OpenAI embedding provider."""

from __future__ import annotations

from openai import AsyncOpenAI, OpenAI

from phoenix.rag.base import EmbeddingProvider
from phoenix.rag.types import EmbeddingResult, EmbeddingUsage, EmbeddingVector


class OpenAIEmbeddingProvider(EmbeddingProvider):
    """Provider for OpenAI embeddings (text-embedding-3-small, text-embedding-3-large)."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        default_model: str = "text-embedding-3-small",
    ) -> None:
        super().__init__(api_key, base_url, default_model)
        self._client = OpenAI(api_key=api_key, base_url=base_url)
        self._async_client = AsyncOpenAI(api_key=api_key, base_url=base_url)

    def embed(self, texts: str | list[str], model: str | None = None) -> EmbeddingResult:
        if isinstance(texts, str):
            texts = [texts]

        raw = self._client.embeddings.create(
            input=texts,
            model=model or self.default_model,
        )

        embeddings = [
            EmbeddingVector(
                vector=data.embedding,
                model=raw.model,
                dimension=len(data.embedding),
            )
            for data in raw.data
        ]

        usage = None
        if raw.usage:
            usage = EmbeddingUsage(
                prompt_tokens=raw.usage.prompt_tokens,
                total_tokens=raw.usage.total_tokens,
            )

        return EmbeddingResult(embeddings=embeddings, usage=usage)

    async def aembed(self, texts: str | list[str], model: str | None = None) -> EmbeddingResult:
        if isinstance(texts, str):
            texts = [texts]

        raw = await self._async_client.embeddings.create(
            input=texts,
            model=model or self.default_model,
        )

        embeddings = [
            EmbeddingVector(
                vector=data.embedding,
                model=raw.model,
                dimension=len(data.embedding),
            )
            for data in raw.data
        ]

        usage = None
        if raw.usage:
            usage = EmbeddingUsage(
                prompt_tokens=raw.usage.prompt_tokens,
                total_tokens=raw.usage.total_tokens,
            )

        return EmbeddingResult(embeddings=embeddings, usage=usage)
