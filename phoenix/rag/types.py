"""Shared types for the RAG module."""

from __future__ import annotations

from pydantic import BaseModel


class EmbeddingVector(BaseModel):
    """A single embedding — a list of floats."""

    vector: list[float]
    model: str
    dimension: int


class EmbeddingResult(BaseModel):
    """Result of embedding one or more texts."""

    embeddings: list[EmbeddingVector]
    usage: "EmbeddingUsage | None" = None


class EmbeddingUsage(BaseModel):
    """Token usage for an embedding call."""

    prompt_tokens: int = 0
    total_tokens: int = 0
