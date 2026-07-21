"""Unit tests for embedding providers."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from phoenix.rag.providers.openai import OpenAIEmbeddingProvider
from phoenix.rag.types import EmbeddingResult, EmbeddingVector


@pytest.fixture
def provider() -> OpenAIEmbeddingProvider:
    return OpenAIEmbeddingProvider(api_key="fake")


class TestEmbedSingle:
    def test_returns_list_of_one_for_string(self, provider):
        with patch.object(provider._client.embeddings, "create") as mock_create:
            mock_data = MagicMock()
            mock_data.embedding = [0.1, 0.2, 0.3]
            mock_create.return_value = MagicMock(
                data=[mock_data],
                model="text-embedding-3-small",
                usage=MagicMock(prompt_tokens=3, total_tokens=3),
            )

            result = provider.embed("hello")

            assert len(result.embeddings) == 1
            assert result.embeddings[0].dimension == 3

    def test_uses_default_model(self, provider):
        with patch.object(provider._client.embeddings, "create") as mock_create:
            mock_data = MagicMock()
            mock_data.embedding = [0.1]
            mock_create.return_value = MagicMock(
                data=[mock_data],
                model="text-embedding-3-small",
                usage=MagicMock(prompt_tokens=1, total_tokens=1),
            )

            provider.embed("hello")
            assert mock_create.call_args[1]["model"] == "text-embedding-3-small"

    def test_override_model(self, provider):
        with patch.object(provider._client.embeddings, "create") as mock_create:
            mock_data = MagicMock()
            mock_data.embedding = [0.1]
            mock_create.return_value = MagicMock(
                data=[mock_data],
                model="text-embedding-3-large",
                usage=MagicMock(prompt_tokens=1, total_tokens=1),
            )

            provider.embed("hello", model="text-embedding-3-large")
            assert mock_create.call_args[1]["model"] == "text-embedding-3-large"


class TestEmbedBatch:
    def test_returns_multiple_vectors(self, provider):
        with patch.object(provider._client.embeddings, "create") as mock_create:
            mock_data_1 = MagicMock()
            mock_data_1.embedding = [0.1, 0.2]
            mock_data_2 = MagicMock()
            mock_data_2.embedding = [0.3, 0.4]
            mock_create.return_value = MagicMock(
                data=[mock_data_1, mock_data_2],
                model="text-embedding-3-small",
                usage=MagicMock(prompt_tokens=6, total_tokens=6),
            )

            result = provider.embed(["hello", "world"])

            assert len(result.embeddings) == 2
            assert result.usage.prompt_tokens == 6


class TestEmbedUsage:
    def test_usage_present_when_api_returns_it(self, provider):
        with patch.object(provider._client.embeddings, "create") as mock_create:
            mock_data = MagicMock()
            mock_data.embedding = [0.1]
            mock_create.return_value = MagicMock(
                data=[mock_data],
                model="text-embedding-3-small",
                usage=MagicMock(prompt_tokens=5, total_tokens=5),
            )

            result = provider.embed("hello")
            assert result.usage.prompt_tokens == 5


class TestEmbeddingVector:
    def test_model_dump(self):
        v = EmbeddingVector(vector=[0.1, 0.2], model="test", dimension=2)
        d = v.model_dump()
        assert d["dimension"] == 2
        assert len(d["vector"]) == 2
