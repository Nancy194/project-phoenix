"""Unit tests for RAG evaluation metrics."""

from __future__ import annotations

from unittest.mock import MagicMock

from phoenix.eval.metrics import (
    ContextRelevanceMetric,
    FaithfulnessMetric,
    RAGEvaluator,
)
from phoenix.llm.types import LLMResponse

FAITHFUL_JSON = """{
  "score": 1.0,
  "claims": [
    {"text": "return within 7 days", "supported": true},
    {"text": "refund within 3 days", "supported": true}
  ],
  "reasoning": "All claims are explicitly supported by the context."
}"""

UNFAITHFUL_JSON = """{
  "score": 0.0,
  "claims": [
    {"text": "free returns forever", "supported": false}
  ],
  "reasoning": "The claim contradicts the context."
}"""

RELEVANT_JSON = """{
  "score": 1.0,
  "ratings": [
    {"index": 0, "rating": 3, "reason": "Directly about return policy"},
    {"index": 1, "rating": 3, "reason": "Covers refund timeline"}
  ],
  "reasoning": "All contexts are highly relevant."
}"""

IRRELEVANT_JSON = """{
  "score": 0.0,
  "ratings": [
    {"index": 0, "rating": 1, "reason": "About shipping, not returns"}
  ],
  "reasoning": "Context is about a different topic."
}"""


def make_response(content: str) -> LLMResponse:
    return LLMResponse(content=content, model="metric-model")


class TestFaithfulness:
    def test_perfect_faithfulness(self):
        llm = MagicMock()
        llm.chat.return_value = make_response(FAITHFUL_JSON)
        metric = FaithfulnessMetric(llm)

        result = metric.evaluate(
            answer="You can return within 7 days and get a refund within 3 days.",
            contexts=["Return policy: 7-day return, refund in 3 days."],
        )

        assert result.metric == "faithfulness"
        assert result.score == 1.0
        assert "All claims" in result.reasoning

    def test_zero_faithfulness(self):
        llm = MagicMock()
        llm.chat.return_value = make_response(UNFAITHFUL_JSON)
        metric = FaithfulnessMetric(llm)

        result = metric.evaluate(
            answer="You can return items free forever!",
            contexts=["Return policy: 7-day return, no refund."],
        )

        assert result.score == 0.0
        assert "contradicts" in result.reasoning


class TestContextRelevance:
    def test_perfect_relevance(self):
        llm = MagicMock()
        llm.chat.return_value = make_response(RELEVANT_JSON)
        metric = ContextRelevanceMetric(llm)

        result = metric.evaluate(
            question="What is the return policy?",
            contexts=[
                "Return policy: 7-day return.",
                "Refund processed within 3 business days.",
            ],
        )

        assert result.metric == "context_relevance"
        assert result.score == 1.0

    def test_zero_relevance(self):
        llm = MagicMock()
        llm.chat.return_value = make_response(IRRELEVANT_JSON)
        metric = ContextRelevanceMetric(llm)

        result = metric.evaluate(
            question="What is the return policy?",
            contexts=["Shipping: free shipping on orders over $50."],
        )

        assert result.score == 0.0


class TestRAGEvaluator:
    def test_aggregates_multiple_metrics(self):
        llm = MagicMock()
        # side_effect: faithfulness first, then context_relevance
        llm.chat.side_effect = [
            make_response(FAITHFUL_JSON),
            make_response(RELEVANT_JSON),
        ]
        evaluator = RAGEvaluator(llm)

        result = evaluator.evaluate(
            question="What is the return policy?",
            answer="You can return within 7 days.",
            contexts=["Return policy: 7-day return."],
        )

        assert len(result.metrics) == 2
        metric_names = [m.metric for m in result.metrics]
        assert "faithfulness" in metric_names
        assert "context_relevance" in metric_names
        assert result.overall_score == 1.0
        assert result.passed is True

    def test_passed_based_on_threshold(self):
        llm = MagicMock()
        llm.chat.side_effect = [
            make_response(FAITHFUL_JSON),  # score=1.0
            make_response(IRRELEVANT_JSON),  # score=0.0
        ]
        evaluator = RAGEvaluator(llm, pass_threshold=0.6)

        result = evaluator.evaluate("Q?", "A", ["C"])

        assert result.overall_score == 0.5
        assert result.passed is False  # 0.5 < 0.6

    def test_custom_metrics_list(self):
        llm = MagicMock()
        llm.chat.return_value = make_response(FAITHFUL_JSON)
        evaluator = RAGEvaluator(
            llm,
            metrics=[FaithfulnessMetric(llm)],  # only faithfulness
        )

        result = evaluator.evaluate("Q?", "A", ["C"])

        assert len(result.metrics) == 1
        assert result.metrics[0].metric == "faithfulness"
