"""Unit tests for VectorStore."""

from __future__ import annotations

import pytest

from phoenix.rag.store import SearchResult, VectorStore
from phoenix.rag.types import EmbeddingVector


def make_embedding(vector: list[float], model: str = "test-model") -> EmbeddingVector:
    return EmbeddingVector(vector=vector, model=model, dimension=len(vector))


class TestSearch:
    def test_empty_store_returns_empty(self):
        store = VectorStore()
        results = store.search([1.0, 0.0, 0.0])
        assert results == []

    def test_self_search_is_perfect_match(self):
        store = VectorStore()
        store.add(
            [make_embedding([1.0, 0.0, 0.0])],
            [{"text": "hello"}],
        )
        results = store.search([1.0, 0.0, 0.0], top_k=1)
        assert len(results) == 1
        assert results[0].score == pytest.approx(1.0)
        assert results[0].metadata == {"text": "hello"}

    def test_orthogonal_vectors_score_zero(self):
        store = VectorStore()
        store.add(
            [make_embedding([1.0, 0.0, 0.0])],
            [{"text": "x-axis"}],
        )
        results = store.search([0.0, 1.0, 0.0], top_k=1)
        assert results[0].score == pytest.approx(0.0)

    def test_top_k_limits_results(self):
        store = VectorStore()
        vectors = [
            make_embedding([1.0, 0.0, 0.0]),
            make_embedding([0.0, 1.0, 0.0]),
            make_embedding([0.0, 0.0, 1.0]),
        ]
        store.add(vectors, [{"i": i} for i in range(3)])
        results = store.search([0.5, 0.5, 0.0], top_k=2)
        assert len(results) == 2

    def test_results_sorted_by_score_descending(self):
        store = VectorStore()
        store.add(
            [
                make_embedding([1.0, 0.0, 0.0]),  # perfect match
                make_embedding([0.9, 0.1, 0.0]),  # close
                make_embedding([0.0, 1.0, 0.0]),  # orthogonal
            ],
            [{"id": 1}, {"id": 2}, {"id": 3}],
        )
        results = store.search([1.0, 0.0, 0.0], top_k=3)
        scores = [r.score for r in results]
        assert scores == sorted(scores, reverse=True)
        assert results[0].metadata["id"] == 1

    def test_metadata_roundtrips(self):
        store = VectorStore()
        store.add(
            [make_embedding([0.5, 0.5])],
            [{"text": "原始文本", "chunk_index": 7, "source": "doc.pdf"}],
        )
        results = store.search([0.5, 0.5], top_k=1)
        assert results[0].metadata == {
            "text": "原始文本",
            "chunk_index": 7,
            "source": "doc.pdf",
        }


class TestAdd:
    def test_len_tracks_records(self):
        store = VectorStore()
        assert len(store) == 0
        store.add(
            [make_embedding([1.0, 0.0]), make_embedding([0.0, 1.0])],
            [{}, {}],
        )
        assert len(store) == 2

    def test_batch_add_returns_count(self):
        store = VectorStore()
        count = store.add(
            [make_embedding([1.0]), make_embedding([2.0]), make_embedding([3.0])],
            [{"a": 1}, {"a": 2}, {"a": 3}],
        )
        assert count == 3

    def test_length_mismatch_raises(self):
        store = VectorStore()
        with pytest.raises(ValueError, match="Length mismatch"):
            store.add(
                [make_embedding([1.0]), make_embedding([2.0])],
                [{"only": "one"}],
            )


class TestCosineSimilarity:
    def test_zero_vector_does_not_crash(self):
        store = VectorStore()
        store.add([make_embedding([0.0, 0.0, 0.0])], [{"text": "zero"}])
        results = store.search([0.0, 0.0, 0.0], top_k=1)
        assert results[0].score == 0.0

    def test_partial_match(self):
        store = VectorStore()
        store.add(
            [make_embedding([1.0, 1.0, 0.0])],
            [{"text": "partial"}],
        )
        results = store.search([1.0, 0.0, 0.0], top_k=1)
        # cos = (1*1 + 1*0 + 0*0) / (sqrt(2) * 1) = 1/sqrt(2) ≈ 0.707
        assert results[0].score == pytest.approx(0.707106, abs=1e-4)
