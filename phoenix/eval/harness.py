"""RAG Test Harness — end-to-end quality testing for RAG pipelines."""

from __future__ import annotations

from pydantic import BaseModel

from phoenix.eval.metrics import RAGEvalResult, RAGEvaluator
from phoenix.rag.pipeline import RAGPipeline
from phoenix.rag.store import VectorStore


class RAGTestCase(BaseModel):
    """A single RAG quality test case.

    Usage:
        case = RAGTestCase(
            name="return_policy_basic",
            documents=[("policy.pdf", "Return policy: 7-day return...")],
            question="How do I return an item?",
            expected_context_contains=["7-day return"],
            min_faithfulness=0.7,
            min_context_relevance=0.6,
        )
    """

    name: str
    documents: list[tuple[str, str]]  # [(source, content), ...]
    question: str
    expected_context_contains: list[str] = []
    min_faithfulness: float = 0.7
    min_context_relevance: float = 0.6


class RAGTestResult(BaseModel):
    """Result of running a RAG test case."""

    case_name: str
    answer: str
    metrics: RAGEvalResult
    context_texts: list[str]
    context_checks_passed: bool
    passed: bool
    failures: list[str] = []


class RAGTestHarness:
    """Runs RAG test cases and reports quality results.

    Usage:
        harness = RAGTestHarness(embedder, llm, evaluator)
        result = harness.run(RAGTestCase(
            name="test_1",
            documents=[("source.txt", "document content...")],
            question="user question?",
        ))
        assert result.passed, result.failures
    """

    def __init__(
        self,
        embedder: "EmbeddingProvider",  # noqa: F821
        llm: "LLM",  # noqa: F821
        evaluator: RAGEvaluator,
    ) -> None:
        self.embedder = embedder
        self.llm = llm
        self.evaluator = evaluator

    def run(self, case: RAGTestCase) -> RAGTestResult:
        """Execute a test case against a clean store and return results."""
        store = VectorStore()
        pipeline = RAGPipeline(self.embedder, store, self.llm)

        for source, content in case.documents:
            pipeline.ingest(content, source=source)

        search_results = pipeline.retrieve(case.question)
        context_texts = [r.metadata.get("text", "") for r in search_results]

        response = pipeline.query(case.question)

        metrics = self.evaluator.evaluate(
            question=case.question,
            answer=response.content,
            contexts=context_texts,
        )

        failures: list[str] = []

        # Per-metric threshold checks
        for m in metrics.metrics:
            if m.metric == "faithfulness" and m.score < case.min_faithfulness:
                failures.append(
                    f"faithfulness {m.score:.2f} < {case.min_faithfulness}"
                )
            elif m.metric == "context_relevance" and m.score < case.min_context_relevance:
                failures.append(
                    f"context_relevance {m.score:.2f} < {case.min_context_relevance}"
                )

        # Context content check
        all_found = True
        for pattern in case.expected_context_contains:
            if not any(pattern in ctx for ctx in context_texts):
                failures.append(f"context missing: '{pattern}'")
                all_found = False

        return RAGTestResult(
            case_name=case.name,
            answer=response.content,
            metrics=metrics,
            context_texts=context_texts,
            context_checks_passed=all_found,
            passed=len(failures) == 0,
            failures=failures,
        )
