"""In-memory vector store with cosine similarity search."""

from __future__ import annotations

import math
from dataclasses import dataclass

from phoenix.rag.types import EmbeddingVector


@dataclass
class VectorRecord:
    """A stored vector with its metadata."""

    vector: list[float]
    metadata: dict


@dataclass
class SearchResult:
    """A single search result with similarity score and metadata."""

    score: float
    metadata: dict


class VectorStore:
    """In-memory vector store with cosine similarity search.

    Usage:
        store = VectorStore()
        store.add(result.embeddings, metadatas)
        results = store.search(query_vector, top_k=5)
    """

    def __init__(self) -> None:
        self._records: list[VectorRecord] = []

    def add(
        self,
        embeddings: list[EmbeddingVector],
        metadatas: list[dict],
    ) -> int:
        """Store embeddings with metadata. Returns total record count."""
        if len(embeddings) != len(metadatas):
            raise ValueError(
                f"Length mismatch: {len(embeddings)} embeddings "
                f"vs {len(metadatas)} metadatas"
            )
        for emb, meta in zip(embeddings, metadatas):
            self._records.append(VectorRecord(vector=emb.vector, metadata=meta))
        return len(self._records)

    def search(
        self,
        query_vector: list[float],
        top_k: int = 5,
    ) -> list[SearchResult]:
        """Return top_k most similar records by cosine similarity."""
        if not self._records:
            return []

        scored = [
            (self._cosine_similarity(query_vector, rec.vector), rec.metadata)
            for rec in self._records
        ]
        scored.sort(key=lambda x: x[0], reverse=True)

        return [
            SearchResult(score=round(score, 6), metadata=metadata)
            for score, metadata in scored[:top_k]
        ]

    def __len__(self) -> int:
        return len(self._records)

    @staticmethod
    def _cosine_similarity(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = math.sqrt(sum(x * x for x in a))
        norm_b = math.sqrt(sum(x * x for x in b))
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)
