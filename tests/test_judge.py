"""Unit tests for EvalJudge (LLM-as-Judge)."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from phoenix.eval.judge import EvalJudge, EvalResult
from phoenix.llm.types import LLMResponse

PERFECT_JSON = """{
  "overall_score": 5,
  "dimensions": [
    {"name": "accuracy", "score": 5, "reasoning": "All facts match the reference."},
    {"name": "relevance", "score": 5, "reasoning": "Directly answers the question."},
    {"name": "completeness", "score": 5, "reasoning": "Covers all key information."}
  ],
  "summary": "Perfect answer."
}"""

PARTIAL_JSON = """{
  "overall_score": 2,
  "dimensions": [
    {"name": "accuracy", "score": 2, "reasoning": "Several factual errors."},
    {"name": "relevance", "score": 4, "reasoning": "Mostly on topic."},
    {"name": "completeness", "score": 1, "reasoning": "Missing most key points."}
  ],
  "summary": "Incomplete and partially incorrect."
}"""


def make_response(content: str) -> LLMResponse:
    return LLMResponse(content=content, model="judge-model")


class TestEvalJudge:
    def test_evaluate_returns_result(self):
        llm = MagicMock()
        llm.chat.return_value = make_response(PERFECT_JSON)
        judge = EvalJudge(llm)

        result = judge.evaluate(
            question="What is 2+2?",
            answer="4",
            reference="2+2=4",
        )

        assert isinstance(result, EvalResult)
        assert result.overall_score == 5
        assert result.passed is True

    def test_dimensions_are_parsed(self):
        llm = MagicMock()
        llm.chat.return_value = make_response(PERFECT_JSON)
        judge = EvalJudge(llm)

        result = judge.evaluate("Q?", "A", "Ref")

        assert len(result.dimensions) == 3
        names = [d.name for d in result.dimensions]
        assert "accuracy" in names
        assert "relevance" in names
        assert "completeness" in names
        for d in result.dimensions:
            assert 1 <= d.score <= 5

    def test_passed_when_score_equals_threshold(self):
        llm = MagicMock()
        llm.chat.return_value = make_response(PERFECT_JSON)  # score=5
        judge = EvalJudge(llm, pass_threshold=5)

        result = judge.evaluate("Q?", "A", "Ref")

        assert result.overall_score == 5
        assert result.passed is True

    def test_failed_when_score_below_threshold(self):
        llm = MagicMock()
        llm.chat.return_value = make_response(PARTIAL_JSON)  # score=2
        judge = EvalJudge(llm, pass_threshold=3)

        result = judge.evaluate("Q?", "A", "Ref")

        assert result.overall_score == 2
        assert result.passed is False

    def test_parses_json_from_markdown_block(self):
        llm = MagicMock()
        wrapped = f"```json\n{PERFECT_JSON}\n```"
        llm.chat.return_value = make_response(wrapped)
        judge = EvalJudge(llm)

        result = judge.evaluate("Q?", "A", "Ref")

        assert result.overall_score == 5

    def test_parse_failure_raises_value_error(self):
        llm = MagicMock()
        llm.chat.return_value = make_response("Not JSON at all, just some random text.")
        judge = EvalJudge(llm)

        with pytest.raises(ValueError, match="Could not parse JSON"):
            judge.evaluate("Q?", "A", "Ref")

    def test_custom_pass_threshold(self):
        llm = MagicMock()
        llm.chat.return_value = make_response(PARTIAL_JSON)  # score=2
        judge = EvalJudge(llm, pass_threshold=2)

        result = judge.evaluate("Q?", "A", "Ref")

        assert result.overall_score == 2
        assert result.passed is True  # 2 >= 2

    def test_summary_is_extracted(self):
        llm = MagicMock()
        llm.chat.return_value = make_response(PERFECT_JSON)
        judge = EvalJudge(llm)

        result = judge.evaluate("Q?", "A", "Ref")

        assert result.summary == "Perfect answer."

    def test_judge_receives_system_and_user_messages(self):
        """Verify the prompt structure sent to the judge LLM."""
        llm = MagicMock()
        llm.chat.return_value = make_response(PERFECT_JSON)
        judge = EvalJudge(llm)

        judge.evaluate(
            question="What is X?",
            answer="X is 1.",
            reference="X equals 1.",
        )

        request = llm.chat.call_args[0][0]
        assert len(request.messages) == 2
        assert request.messages[0].role.value == "system"
        assert "expert evaluator" in request.messages[0].content.lower()
        assert request.messages[1].role.value == "user"
        assert "What is X?" in request.messages[1].content
        assert "X is 1." in request.messages[1].content
        assert "X equals 1." in request.messages[1].content
        assert request.temperature == 0.0
