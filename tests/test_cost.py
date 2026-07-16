"""Unit tests for cost tracking."""

from __future__ import annotations

from phoenix.llm.cost import CostTracker, calculate_cost, estimate_tokens
from phoenix.llm.types import Usage


class TestCalculateCost:
    def test_gpt4o_cost(self):
        usage = Usage(prompt_tokens=1000, completion_tokens=500, total_tokens=1500)
        cost = calculate_cost("gpt-4o", usage)
        # 1000/1M * $2.50 + 500/1M * $10.00 = $0.0025 + $0.005 = $0.0075
        assert cost == 0.0075

    def test_zero_tokens(self):
        usage = Usage(prompt_tokens=0, completion_tokens=0, total_tokens=0)
        cost = calculate_cost("gpt-4o", usage)
        assert cost == 0.0

    def test_unknown_model_returns_none(self):
        usage = Usage(prompt_tokens=100, completion_tokens=50, total_tokens=150)
        cost = calculate_cost("unknown-model-xyz", usage)
        assert cost is None

    def test_claude_cost(self):
        usage = Usage(prompt_tokens=5000, completion_tokens=2000, total_tokens=7000)
        cost = calculate_cost("claude-sonnet-4-6", usage)
        # 5000/1M * $3 + 2000/1M * $15 = $0.015 + $0.03 = $0.045
        assert cost == 0.045

    def test_single_token_not_rounded_to_zero(self):
        # 1 token should still have a non-zero cost
        usage = Usage(prompt_tokens=100, completion_tokens=0, total_tokens=100)
        cost = calculate_cost("gpt-4o", usage)
        assert cost > 0
        assert cost == 0.00025  # 100/1M * $2.50 = $0.00025


class TestCostTracker:
    def test_accumulates_costs(self):
        tracker = CostTracker()
        tracker.record("gpt-4o", Usage(prompt_tokens=1000, completion_tokens=0, total_tokens=1000))
        tracker.record("gpt-4o", Usage(prompt_tokens=500, completion_tokens=0, total_tokens=500))
        # 0.0025 + 0.00125 = 0.00375
        assert tracker.total_cost == 0.00375

    def test_by_model_breakdown(self):
        tracker = CostTracker()
        tracker.record("gpt-4o", Usage(prompt_tokens=1000, completion_tokens=0, total_tokens=1000))
        tracker.record("gpt-4o-mini", Usage(prompt_tokens=1000, completion_tokens=0, total_tokens=1000))
        # gpt-4o: $0.0025, gpt-4o-mini: $0.00015
        summary = tracker.summary()
        assert "gpt-4o" in summary
        assert "gpt-4o-mini" in summary

    def test_unknown_model_not_counted(self):
        tracker = CostTracker()
        tracker.record("unknown", Usage(prompt_tokens=1000000, completion_tokens=0, total_tokens=1000000))
        assert tracker.total_cost == 0.0

    def test_call_count_includes_unknown(self):
        tracker = CostTracker()
        tracker.record("gpt-4o", Usage(prompt_tokens=100, completion_tokens=0, total_tokens=100))
        tracker.record("unknown", Usage(prompt_tokens=100, completion_tokens=0, total_tokens=100))
        summary = tracker.summary()
        assert "2 calls" in summary


class TestEstimateTokens:
    def test_english_estimation(self):
        text = "Hello world, this is a test."  # 28 chars → ~7 tokens
        tokens = estimate_tokens(text)
        assert 5 <= tokens <= 10

    def test_chinese_estimation(self):
        text = "你好世界这是一个测试"  # 9 Chinese chars → ~6 tokens
        tokens = estimate_tokens(text)
        assert 4 <= tokens <= 8

    def test_mixed_estimation(self):
        text = "Hello 你好 World 世界"
        tokens = estimate_tokens(text)
        assert tokens > 0

    def test_empty_string(self):
        assert estimate_tokens("") == 0
