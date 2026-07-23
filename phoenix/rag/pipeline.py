"""RAG Pipeline — wires chunking, embedding, vector store, and LLM together."""

from __future__ import annotations

from phoenix.llm.types import LLMRequest, LLMResponse, Message, Role
from phoenix.rag.base import EmbeddingProvider
from phoenix.rag.chunker import Chunker
from phoenix.rag.store import SearchResult, VectorStore

RAG_SYSTEM_PROMPT = """\
Answer the user's question based on the following retrieved context.

Context:
{context}

If the context doesn't contain relevant information, say so honestly."""


class RAGPipeline:
    """End-to-end Retrieval-Augmented Generation pipeline.

    Usage:
        pipeline = RAGPipeline(embedder, store, llm)
        pipeline.ingest("文档内容...", source="handbook.pdf")
        answer = pipeline.query("用户问题？")
    """

    def __init__(
        self,
        embedder: EmbeddingProvider,
        store: VectorStore,
        llm: "LLM",  # noqa: F821
        chunker: Chunker | None = None,
    ) -> None:
        self.embedder = embedder
        self.store = store
        self.llm = llm
        self.chunker = chunker or Chunker()

    def ingest(self, document: str, source: str | None = None) -> int:
        """Chunk, embed, and store a document. Returns number of chunks stored."""
        chunks = self.chunker.split(document)
        if not chunks:
            return 0

        result = self.embedder.embed(chunks)
        metadatas = [
            {"text": chunk, "source": source, "chunk_index": i}
            for i, chunk in enumerate(chunks)
        ]
        return self.store.add(result.embeddings, metadatas)

    def retrieve(self, question: str, top_k: int = 5) -> list[SearchResult]:
        """Search for relevant chunks without calling the LLM.

        Returns search results with metadata — useful for testing and debugging.
        """
        result = self.embedder.embed(question)
        query_vector = result.embeddings[0].vector
        return self.store.search(query_vector, top_k=top_k)

    def query(self, question: str, top_k: int = 5) -> LLMResponse:
        """Answer a question using retrieved context."""
        search_results = self.retrieve(question, top_k=top_k)

        if not search_results:
            request = LLMRequest(
                messages=[Message(role=Role.USER, content=question)],
            )
        else:
            context_parts = [
                f"[{i + 1}] {r.metadata.get('text', '')}"
                for i, r in enumerate(search_results)
            ]
            context = "\n\n".join(context_parts)
            system_prompt = RAG_SYSTEM_PROMPT.format(context=context)
            request = LLMRequest(
                messages=[
                    Message(role=Role.SYSTEM, content=system_prompt),
                    Message(role=Role.USER, content=question),
                ],
            )

        return self.llm.chat(request)
