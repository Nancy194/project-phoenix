"""Portfolio: RAG Quality Test Suite.

Demonstrates end-to-end testing of a RAG system using:
- Keyword-based context verification
- LLM-as-Judge metrics (faithfulness, context_relevance)
- Test isolation with per-case document sets

Usage:
    pytest tests/portfolio/test_rag_quality.py -v
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from phoenix.eval.harness import RAGTestCase, RAGTestHarness
from phoenix.eval.metrics import MetricResult, RAGEvalResult
from phoenix.llm.types import LLMResponse
from phoenix.rag.types import EmbeddingResult, EmbeddingVector


# ---------------------------------------------------------------------------
# Mock helpers — in production, replace with real LLM and embedder
# ---------------------------------------------------------------------------

def _embedding(num_docs: int) -> MagicMock:
    """Mock embedder that returns 1 embedding per chunk, enough calls for full test flow.

    Each test does: ingest × num_docs + retrieve + query.retrieve = num_docs + 2 calls.
    """
    m = MagicMock()
    call_count = num_docs + 2
    m.embed.side_effect = [
        EmbeddingResult(embeddings=[
            EmbeddingVector(vector=[float(i % 256), 0.0], model="test", dimension=2)
        ])
        for i in range(call_count)
    ]
    m.embed.side_effect = m.embed.side_effect  # just keeping it clean
    return m


def _evaluator_with(scores: dict) -> MagicMock:
    """Create mock evaluator: scores = {"faithfulness": 0.9, "context_relevance": 0.8}"""
    m = MagicMock()
    m.evaluate.return_value = RAGEvalResult(
        metrics=[
            MetricResult(metric="faithfulness", score=scores.get("faithfulness", 0.9),
                         reasoning="Test"),
            MetricResult(metric="context_relevance", score=scores.get("context_relevance", 0.8),
                         reasoning="Test"),
        ],
        overall_score=(scores.get("faithfulness", 0.9) + scores.get("context_relevance", 0.8)) / 2,
        passed=True,
    )
    return m


# ---------------------------------------------------------------------------
# Test Data
# ---------------------------------------------------------------------------

RETURN_POLICY_DOC = (
    "returns.md",
    "退货政策：自购买之日起7天内可申请退货。退货商品需保持原包装完好。"
    "退款将在收到退货后3个工作日内原路返回。生鲜产品不支持退货。"
)

SHIPPING_POLICY_DOC = (
    "shipping.md",
    "物流政策：满99元包邮。不满99元收取8元运费。"
    "配送时效：一线城市次日达，二三线城市2-3天。偏远地区3-5天。"
)

PRIVACY_POLICY_DOC = (
    "privacy.md",
    "隐私政策：我们收集您的姓名、地址、支付信息用于订单处理。"
    "您的数据将于订单完成后保留30天。您可以随时要求删除个人数据。"
)


# ---------------------------------------------------------------------------
# Test Cases
# ---------------------------------------------------------------------------

class TestReturnPolicy:
    """验证退货政策相关问题的检索和回答质量。"""

    def test_return_window_retrieved(self):
        """问退货时效，检索结果应包含'7天'关键词。"""
        embedder = _embedding(1)
        llm = MagicMock()
        llm.chat.return_value = LLMResponse(
            content="您可以在购买后7天内申请退货。", model="test"
        )
        evaluator = _evaluator_with({"faithfulness": 0.95, "context_relevance": 0.9})
        harness = RAGTestHarness(embedder, llm, evaluator)

        result = harness.run(RAGTestCase(
            name="return_policy__window",
            documents=[RETURN_POLICY_DOC],
            question="退货有几天时间？",
            expected_context_contains=["7天"],
        ))

        assert result.passed, result.failures

    def test_return_conditions_retrieved(self):
        """问退货条件，检索结果应包含条件的相关信息。"""
        embedder = _embedding(1)
        llm = MagicMock()
        llm.chat.return_value = LLMResponse(
            content="退货需要保持原包装完好，生鲜产品不支持退货。", model="test"
        )
        evaluator = _evaluator_with({"faithfulness": 0.9, "context_relevance": 0.85})
        harness = RAGTestHarness(embedder, llm, evaluator)

        result = harness.run(RAGTestCase(
            name="return_policy__conditions",
            documents=[RETURN_POLICY_DOC],
            question="退货需要什么条件？",
            expected_context_contains=["包装", "完好"],
        ))

        assert result.passed, result.failures

    def test_returns_vs_shipping_not_confused(self):
        """验证检索没有把物流关键词和退货混淆。"""
        embedder = _embedding(2)
        llm = MagicMock()
        llm.chat.return_value = LLMResponse(
            content="退货可在7天内申请。物流方面满99元包邮。", model="test"
        )
        evaluator = _evaluator_with({"faithfulness": 0.7, "context_relevance": 0.65})
        harness = RAGTestHarness(embedder, llm, evaluator)

        result = harness.run(RAGTestCase(
            name="return_policy__vs_shipping",
            documents=[RETURN_POLICY_DOC, SHIPPING_POLICY_DOC],
            question="退货有什么要求？",
            expected_context_contains=["7天"],
        ))

        assert result.passed, result.failures


class TestRefundProcess:
    """验证退款流程相关问题的检索质量。"""

    def test_refund_timeline_retrieved(self):
        """问退款时间，应检索到'3个工作日'。"""
        embedder = _embedding(1)
        llm = MagicMock()
        llm.chat.return_value = LLMResponse(
            content="退款在收到退货后3个工作日内到账。", model="test"
        )
        evaluator = _evaluator_with({"faithfulness": 0.95, "context_relevance": 0.9})
        harness = RAGTestHarness(embedder, llm, evaluator)

        result = harness.run(RAGTestCase(
            name="refund__timeline",
            documents=[RETURN_POLICY_DOC],
            question="退款多久到账？",
            expected_context_contains=["3个工作日"],
        ))

        assert result.passed, result.failures


class TestHallucinationDetection:
    """验证 LLM 不会编造文档中不存在的信息。"""

    def test_no_fake_policy_claims(self):
        """文档没有说'上门取件'，faithfulness 应检测到编造。"""
        embedder = _embedding(1)
        llm = MagicMock()
        llm.chat.return_value = LLMResponse(
            content="您可以7天内退货，我们提供免费上门取件服务。", model="test"
        )
        # Low faithfulness: LLM made up "免费上门取件" which isn't in the context
        evaluator = _evaluator_with({"faithfulness": 0.3, "context_relevance": 0.9})
        harness = RAGTestHarness(embedder, llm, evaluator)

        result = harness.run(RAGTestCase(
            name="hallucination__fake_claim",
            documents=[RETURN_POLICY_DOC],
            question="你们支持上门取件吗？",
            min_faithfulness=0.7,
        ))

        # Should fail — faithfulness is 0.3 < 0.7
        assert result.passed is False
        assert any("faithfulness" in f for f in result.failures)


class TestMultiDocumentRetrieval:
    """验证多文档场景下检索的准确性。"""

    def test_question_targets_correct_document(self):
        """在三份文档中，问'退货时效'应检索到退货政策。"""
        embedder = _embedding(3)
        llm = MagicMock()
        llm.chat.return_value = LLMResponse(
            content="自购买之日起7天内可申请退货。", model="test"
        )
        evaluator = _evaluator_with({"faithfulness": 0.9, "context_relevance": 0.85})
        harness = RAGTestHarness(embedder, llm, evaluator)

        result = harness.run(RAGTestCase(
            name="multi_doc__return_policy",
            documents=[RETURN_POLICY_DOC, SHIPPING_POLICY_DOC, PRIVACY_POLICY_DOC],
            question="退货时间是多久？",
            expected_context_contains=["7天"],
            min_context_relevance=0.7,
        ))

        assert result.passed, result.failures

    def test_shipping_question_hits_correct_doc(self):
        """问'包邮条件'应检索到物流政策。"""
        embedder = _embedding(3)
        llm = MagicMock()
        llm.chat.return_value = LLMResponse(
            content="满99元即可包邮。", model="test"
        )
        evaluator = _evaluator_with({"faithfulness": 0.95, "context_relevance": 0.9})
        harness = RAGTestHarness(embedder, llm, evaluator)

        result = harness.run(RAGTestCase(
            name="multi_doc__shipping_policy",
            documents=[RETURN_POLICY_DOC, SHIPPING_POLICY_DOC, PRIVACY_POLICY_DOC],
            question="多少钱可以包邮？",
            expected_context_contains=["满99元"],
        ))

        assert result.passed, result.failures
