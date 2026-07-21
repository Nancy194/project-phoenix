"""Unit tests for RAGPipeline."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from phoenix.llm.types import LLMResponse
from phoenix.rag.chunker import Chunker
from phoenix.rag.pipeline import RAG_SYSTEM_PROMPT, RAGPipeline
from phoenix.rag.store import VectorStore
from phoenix.rag.types import EmbeddingResult, EmbeddingVector


def make_result(vectors: list[list[float]]) -> EmbeddingResult:
    embeddings = [
        EmbeddingVector(vector=v, model="test", dimension=len(v)) for v in vectors
    ]
    return EmbeddingResult(embeddings=embeddings)


class TestIngest:
    def test_stores_chunks_with_metadata(self):
        embedder = MagicMock()
        embedder.embed.return_value = make_result([[1.0, 0.0], [0.0, 1.0]])
        store = VectorStore()
        llm = MagicMock()
        pipeline = RAGPipeline(
            embedder, store, llm, chunker=Chunker(chunk_size=5)
        )

        count = pipeline.ingest("段落A。\n\n段落B。", source="handbook.pdf")

        assert count == 2
        assert len(store) == 2
        results = store.search([1.0, 0.0], top_k=1)
        assert results[0].metadata["source"] == "handbook.pdf"
        assert results[0].metadata["chunk_index"] == 0

    def test_empty_document_returns_zero(self):
        embedder = MagicMock()
        store = VectorStore()
        llm = MagicMock()
        pipeline = RAGPipeline(embedder, store, llm)

        count = pipeline.ingest("")

        assert count == 0
        assert len(store) == 0
        embedder.embed.assert_not_called()

    def test_metadata_source_defaults_to_none(self):
        embedder = MagicMock()
        embedder.embed.return_value = make_result([[0.5, 0.5]])
        store = VectorStore()
        llm = MagicMock()
        pipeline = RAGPipeline(embedder, store, llm)

        pipeline.ingest("单段文本")

        results = store.search([0.5, 0.5], top_k=1)
        assert results[0].metadata["source"] is None


class TestQuery:
    def test_returns_llm_response(self):
        embedder = MagicMock()
        embedder.embed.return_value = make_result([[1.0, 0.0]])
        store = VectorStore()
        llm = MagicMock()
        llm.chat.return_value = LLMResponse(content="测试回答", model="test")
        pipeline = RAGPipeline(embedder, store, llm)

        response = pipeline.query("问题？")

        assert response.content == "测试回答"
        assert response.model == "test"

    def test_includes_context_in_system_prompt(self):
        store = VectorStore()
        store.add(
            [EmbeddingVector(vector=[1.0, 0.0], model="t", dimension=2)],
            [{"text": "相关文档内容", "source": "t.txt", "chunk_index": 0}],
        )
        embedder = MagicMock()
        embedder.embed.return_value = make_result([[1.0, 0.0]])
        llm = MagicMock()
        llm.chat.return_value = LLMResponse(content="回答", model="test")
        pipeline = RAGPipeline(embedder, store, llm)

        pipeline.query("问题？")

        request = llm.chat.call_args[0][0]
        system_msg = request.messages[0]
        assert system_msg.role.value == "system"
        assert "相关文档内容" in system_msg.content
        assert "[1]" in system_msg.content

    def test_empty_store_no_system_prompt(self):
        embedder = MagicMock()
        embedder.embed.return_value = make_result([[1.0, 0.0]])
        store = VectorStore()
        llm = MagicMock()
        llm.chat.return_value = LLMResponse(content="不知道", model="test")
        pipeline = RAGPipeline(embedder, store, llm)

        pipeline.query("问题？")

        request = llm.chat.call_args[0][0]
        assert len(request.messages) == 1
        assert request.messages[0].role.value == "user"

    def test_respects_top_k(self):
        store = VectorStore()
        store.add(
            [
                EmbeddingVector(vector=[1.0, 0.0], model="t", dimension=2),
                EmbeddingVector(vector=[0.9, 0.1], model="t", dimension=2),
                EmbeddingVector(vector=[0.0, 1.0], model="t", dimension=2),
            ],
            [
                {"text": "文档A"},
                {"text": "文档B"},
                {"text": "文档C"},
            ],
        )
        embedder = MagicMock()
        embedder.embed.return_value = make_result([[1.0, 0.0]])
        llm = MagicMock()
        llm.chat.return_value = LLMResponse(content="回答", model="test")
        pipeline = RAGPipeline(embedder, store, llm)

        pipeline.query("问题？", top_k=2)

        request = llm.chat.call_args[0][0]
        system = request.messages[0].content
        assert "[1]" in system
        assert "[2]" in system
        assert "[3]" not in system  # top_k=2, third result excluded


class TestSystemPrompt:
    def test_prompt_template_format(self):
        prompt = RAG_SYSTEM_PROMPT.format(context="测试上下文")
        assert "测试上下文" in prompt
        assert "Answer the user's question" in prompt

    def test_context_formatting(self):
        store = VectorStore()
        store.add(
            [EmbeddingVector(vector=[1.0], model="t", dimension=1)],
            [{"text": "第一段内容"}],
        )
        store.add(
            [EmbeddingVector(vector=[0.5], model="t", dimension=1)],
            [{"text": "第二段内容"}],
        )
        embedder = MagicMock()
        embedder.embed.return_value = make_result([[1.0]])
        llm = MagicMock()
        llm.chat.return_value = LLMResponse(content="答", model="test")
        pipeline = RAGPipeline(embedder, store, llm)

        pipeline.query("问？", top_k=2)

        request = llm.chat.call_args[0][0]
        system = request.messages[0].content
        assert "[1] 第一段内容" in system
        assert "[2] 第二段内容" in system
