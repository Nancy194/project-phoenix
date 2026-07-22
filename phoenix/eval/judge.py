"""LLM-as-Judge — use one LLM to evaluate another LLM's outputs."""

from __future__ import annotations

import json
import re

from pydantic import BaseModel

from phoenix.llm.types import LLMRequest, Message, Role

JUDGE_SYSTEM_PROMPT = """\
You are an expert evaluator of AI-generated answers. Your job is to score an answer against a reference.

Evaluate on these dimensions (each scored 1-5):
- accuracy: Is the answer factually correct based on the reference? (1=completely wrong, 5=perfectly correct)
- relevance: Does the answer directly address the question? (1=off-topic, 5=perfectly relevant)
- completeness: Does the answer cover the key information from the reference? (1=misses everything, 5=covers everything)

Return ONLY a JSON object (no markdown, no extra text) in this exact format:
{
  "overall_score": <1-5 integer>,
  "dimensions": [
    {"name": "accuracy", "score": <1-5>, "reasoning": "<one sentence>"},
    {"name": "relevance", "score": <1-5>, "reasoning": "<one sentence>"},
    {"name": "completeness", "score": <1-5>, "reasoning": "<one sentence>"}
  ],
  "summary": "<one-sentence overall assessment>"
}"""


class EvalDimension(BaseModel):
    """Score and reasoning for a single evaluation dimension."""

    name: str
    score: int
    reasoning: str


class EvalResult(BaseModel):
    """Result of an LLM-as-Judge evaluation."""

    overall_score: int
    dimensions: list[EvalDimension]
    summary: str
    passed: bool = False


class EvalJudge:
    """Uses an LLM to score another LLM's answer against a reference.

    Usage:
        judge = EvalJudge(llm)
        result = judge.evaluate(
            question="What is the return policy?",
            answer="You can return items within 7 days.",
            reference="Return policy: 7-day return, refund within 3 business days.",
        )
        print(f"Score: {result.overall_score}/5, Passed: {result.passed}")
    """

    def __init__(self, llm: "LLM", pass_threshold: int = 3) -> None:  # noqa: F821
        self.llm = llm
        self.pass_threshold = pass_threshold

    def evaluate(
        self,
        question: str,
        answer: str,
        reference: str,
    ) -> EvalResult:
        """Score an answer against a reference.

        Args:
            question: The user's question.
            answer: The AI's answer to evaluate.
            reference: The ground-truth or reference document.
        """
        user_prompt = f"""\
Question: {question}

Answer to evaluate: {answer}

Reference: {reference}"""

        llm_request = LLMRequest(
            messages=[
                Message(role=Role.SYSTEM, content=JUDGE_SYSTEM_PROMPT),
                Message(role=Role.USER, content=user_prompt),
            ],
            temperature=0.0,  # deterministic scoring
        )
        response = self.llm.chat(llm_request)
        data = self._parse_json(response.content)
        return self._build_result(data)

    def _parse_json(self, raw: str) -> dict:
        """Extract JSON from LLM response, handling markdown wrapping."""
        # Try direct parse first
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            pass
        # Try extracting from ```json ... ``` block
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match:
            return json.loads(match.group())
        raise ValueError(f"Could not parse JSON from judge response: {raw[:200]}")

    def _build_result(self, data: dict) -> EvalResult:
        dimensions = [
            EvalDimension(name=d["name"], score=d["score"], reasoning=d["reasoning"])
            for d in data["dimensions"]
        ]
        return EvalResult(
            overall_score=data["overall_score"],
            dimensions=dimensions,
            summary=data["summary"],
            passed=data["overall_score"] >= self.pass_threshold,
        )
