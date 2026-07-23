"""Unit tests for RAGTestHarness."""

from __future__ import annotations

from unittest.mock import MagicMock

from phoenix.eval.harness import RAGTestCase, RAGTestHarness
from phoenix.eval.metrics import MetricResult, RAGEvalResult
from phoenix.llm.types import LLMResponse
from phoenix.rag.types import EmbeddingResult, EmbeddingVector


def make_embedding_result(count: int) -> EmbeddingResult:
    embeddings = [
        EmbeddingVector(vector=[float(i), 0.0], model="test", dimension=2)
        for i in range(count)
    ]
    return EmbeddingResult(embeddings=embeddings)


def make_passing_metrics() -> RAGEvalResult:
    return RAGEvalResult(
        metrics=[
            MetricResult(metric="faithfulness", score=0.9, reasoning="good"),
            MetricResult(metric="context_relevance", score=0.8, reasoning="ok"),
        ],
        overall_score=0.85,
        passed=True,
    )


def make_failing_metrics() -> RAGEvalResult:
    return RAGEvalResult(
        metrics=[
            MetricResult(metric="faithfulness", score=0.3, reasoning="bad"),
            MetricResult(metric="context_relevance", score=0.2, reasoning="bad"),
        ],
        overall_score=0.25,
        passed=False,
    )


class TestRAGTestHarness:
    def test_all_checks_pass(self):
        embedder = MagicMock()
        embedder.embed.return_value = make_embedding_result(1)
        llm = MagicMock()
        llm.chat.return_value = LLMResponse(content="test answer", model="test")
        evaluator = MagicMock()
        evaluator.evaluate.return_value = make_passing_metrics()
        harness = RAGTestHarness(embedder, llm, evaluator)

        result = harness.run(
            RAGTestCase(
                name="test_1",
                documents=[("doc.txt", "Return policy: 7-day return.")],
                question="How to return?",
                expected_context_contains=["7-day"],
            )
        )

        assert result.passed is True
        assert result.failures == []
        assert result.answer == "test answer"
        assert len(result.context_texts) > 0

    def test_faithfulness_below_threshold_fails(self):
        embedder = MagicMock()
        embedder.embed.return_value = make_embedding_result(1)
        llm = MagicMock()
        llm.chat.return_value = LLMResponse(content="bad answer", model="test")
        evaluator = MagicMock()
        evaluator.evaluate.return_value = make_failing_metrics()
        harness = RAGTestHarness(embedder, llm, evaluator)

        result = harness.run(
            RAGTestCase(
                name="test_2",
                documents=[("doc.txt", "Content.")],
                question="Q?",
                min_faithfulness=0.7,
            )
        )

        assert result.passed is False
        assert any("faithfulness" in f for f in result.failures)

    def test_context_content_missing_fails(self):
        embedder = MagicMock()
        embedder.embed.return_value = make_embedding_result(1)
        llm = MagicMock()
        llm.chat.return_value = LLMResponse(content="answer", model="test")
        evaluator = MagicMock()
        evaluator.evaluate.return_value = make_passing_metrics()
        harness = RAGTestHarness(embedder, llm, evaluator)

        result = harness.run(
            RAGTestCase(
                name="test_3",
                documents=[("doc.txt", "Shipping is free.")],
                question="What about returns?",
                expected_context_contains=["return policy"],
            )
        )

        assert result.passed is False
        assert any("context missing" in f for f in result.failures)

    def test_multiple_patterns_all_checked(self):
        embedder = MagicMock()
        # ingest doc1, ingest doc2, retrieve, query→retrieve = 4 calls
        embedder.embed.side_effect = [
            make_embedding_result(1),
            make_embedding_result(1),
            make_embedding_result(1),
            make_embedding_result(1),
        ]
        llm = MagicMock()
        llm.chat.return_value = LLMResponse(content="answer", model="test")
        evaluator = MagicMock()
        evaluator.evaluate.return_value = make_passing_metrics()
        harness = RAGTestHarness(embedder, llm, evaluator)

        result = harness.run(
            RAGTestCase(
                name="test_4",
                documents=[
                    ("a.txt", "Returns are accepted within 7 days."),
                    ("b.txt", "Refunds take 3 days."),
                ],
                question="Return policy?",
                expected_context_contains=["7 days", "Refunds"],
            )
        )

        assert result.passed is True

    def test_no_expected_context_always_passes_check(self):
        embedder = MagicMock()
        embedder.embed.return_value = make_embedding_result(1)
        llm = MagicMock()
        llm.chat.return_value = LLMResponse(content="answer", model="test")
        evaluator = MagicMock()
        evaluator.evaluate.return_value = make_passing_metrics()
        harness = RAGTestHarness(embedder, llm, evaluator)

        result = harness.run(
            RAGTestCase(
                name="test_5",
                documents=[("doc.txt", "Content.")],
                question="Q?",
                expected_context_contains=[],  # no expectations
            )
        )

        assert result.context_checks_passed is True
        assert result.passed is True

    def test_case_name_preserved_in_result(self):
        embedder = MagicMock()
        embedder.embed.return_value = make_embedding_result(1)
        llm = MagicMock()
        llm.chat.return_value = LLMResponse(content="a", model="test")
        evaluator = MagicMock()
        evaluator.evaluate.return_value = make_passing_metrics()
        harness = RAGTestHarness(embedder, llm, evaluator)

        result = harness.run(
            RAGTestCase(
                name="return_policy_happy_path",
                documents=[("doc.txt", "Content.")],
                question="Q?",
            )
        )

        assert result.case_name == "return_policy_happy_path"
