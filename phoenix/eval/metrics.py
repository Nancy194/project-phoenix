"""RAG evaluation metrics — faithfulness, context relevance, and composite scoring."""

from __future__ import annotations

import json
import re

from pydantic import BaseModel

from phoenix.llm.types import LLMRequest, Message, Role

FAITHFULNESS_PROMPT = """\
You are evaluating whether an AI answer is faithful to the provided context.

Task:
1. Break the answer into individual factual claims.
2. For each claim, check if it is explicitly supported by the context.
3. Score = (number of supported claims) / (total claims).

Return ONLY a JSON object (no markdown):
{
  "score": <0.0-1.0>,
  "claims": [{"text": "<claim>", "supported": true/false}],
  "reasoning": "<one-sentence summary>"
}"""

CONTEXT_RELEVANCE_PROMPT = """\
You are evaluating whether retrieved documents are relevant to a question.

Task:
1. For each context document, rate its relevance to the question on a 1-3 scale:
   1 = not relevant at all
   2 = somewhat relevant
   3 = highly relevant
2. Score = (sum of relevance ratings) / (number of documents × 3).

Return ONLY a JSON object (no markdown):
{
  "score": <0.0-1.0>,
  "ratings": [{"index": <0-based>, "rating": <1-3>, "reason": "<why>"}],
  "reasoning": "<one-sentence summary>"
}"""


class MetricResult(BaseModel):
    """Result of a single evaluation metric."""

    metric: str
    score: float
    reasoning: str


class RAGEvalResult(BaseModel):
    """Aggregate result from multiple RAG evaluation metrics."""

    metrics: list[MetricResult]
    overall_score: float
    passed: bool = False


class _BaseMetric:
    """Shared logic for LLM-based metrics."""

    def __init__(self, llm: "LLM", name: str) -> None:  # noqa: F821
        self.llm = llm
        self.name = name

    def _call_judge(self, system_prompt: str, user_prompt: str) -> dict:
        request = LLMRequest(
            messages=[
                Message(role=Role.SYSTEM, content=system_prompt),
                Message(role=Role.USER, content=user_prompt),
            ],
            temperature=0.0,
        )
        response = self.llm.chat(request)
        return self._parse_json(response.content)

    @staticmethod
    def _parse_json(raw: str) -> dict:
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            pass
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match:
            return json.loads(match.group())
        raise ValueError(f"Could not parse JSON from metric response: {raw[:200]}")


class FaithfulnessMetric(_BaseMetric):
    """Checks whether an answer's claims are supported by the retrieved context.

    Score close to 1.0 = answer is grounded in context (no hallucination).
    Score close to 0.0 = answer fabricates claims not in context.
    """

    def __init__(self, llm: "LLM") -> None:  # noqa: F821
        super().__init__(llm, name="faithfulness")

    def evaluate(self, answer: str, contexts: list[str]) -> MetricResult:
        context_text = "\n\n---\n\n".join(
            f"[{i}] {c}" for i, c in enumerate(contexts)
        )
        user_prompt = f"Answer:\n{answer}\n\nContexts:\n{context_text}"
        data = self._call_judge(FAITHFULNESS_PROMPT, user_prompt)
        return MetricResult(
            metric=self.name,
            score=data["score"],
            reasoning=data["reasoning"],
        )


class ContextRelevanceMetric(_BaseMetric):
    """Checks whether retrieved contexts are relevant to the question.

    Score close to 1.0 = all retrieved documents are relevant (good retrieval).
    Score close to 0.0 = retrieved documents are off-topic (poor retrieval).
    """

    def __init__(self, llm: "LLM") -> None:  # noqa: F821
        super().__init__(llm, name="context_relevance")

    def evaluate(self, question: str, contexts: list[str]) -> MetricResult:
        context_text = "\n\n---\n\n".join(
            f"[{i}] {c}" for i, c in enumerate(contexts)
        )
        user_prompt = f"Question: {question}\n\nRetrieved contexts:\n{context_text}"
        data = self._call_judge(CONTEXT_RELEVANCE_PROMPT, user_prompt)
        return MetricResult(
            metric=self.name,
            score=data["score"],
            reasoning=data["reasoning"],
        )


class RAGEvaluator:
    """Runs multiple RAG metrics and returns an aggregate result.

    Usage:
        evaluator = RAGEvaluator(llm, metrics=[
            FaithfulnessMetric(llm),
            ContextRelevanceMetric(llm),
        ])
        result = evaluator.evaluate(
            question="What is the return policy?",
            answer="You can return items within 7 days.",
            contexts=["Return policy: 7-day return, refund in 3 days."],
        )
    """

    def __init__(
        self,
        llm: "LLM",  # noqa: F821
        metrics: list[_BaseMetric] | None = None,
        pass_threshold: float = 0.6,
    ) -> None:
        self.llm = llm
        self.metrics = metrics or [
            FaithfulnessMetric(llm),
            ContextRelevanceMetric(llm),
        ]
        self.pass_threshold = pass_threshold

    def evaluate(
        self,
        question: str,
        answer: str,
        contexts: list[str],
    ) -> RAGEvalResult:
        results: list[MetricResult] = []
        for metric in self.metrics:
            if isinstance(metric, FaithfulnessMetric):
                results.append(metric.evaluate(answer, contexts))
            elif isinstance(metric, ContextRelevanceMetric):
                results.append(metric.evaluate(question, contexts))

        overall = sum(r.score for r in results) / len(results) if results else 0.0
        return RAGEvalResult(
            metrics=results,
            overall_score=round(overall, 4),
            passed=overall >= self.pass_threshold,
        )
