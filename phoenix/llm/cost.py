"""Cost tracking for LLM API calls.

Converts token usage into USD cost using per-model pricing.
Pricing is per 1M tokens.

Usage:
    from phoenix.llm.cost import calculate_cost
    cost = calculate_cost("gpt-4o", usage)
    # → 0.000125 (USD)
"""

from __future__ import annotations

from phoenix.llm.types import Usage

# Pricing in USD per 1 million tokens. Updated: 2026-07.
# Source: https://openai.com/pricing / https://www.anthropic.com/pricing
_PRICING: dict[str, dict[str, float]] = {
    # OpenAI
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "gpt-4-turbo": {"input": 10.00, "output": 30.00},
    "gpt-4": {"input": 30.00, "output": 60.00},
    "gpt-3.5-turbo": {"input": 0.50, "output": 1.50},
    # Anthropic
    "claude-sonnet-4-6": {"input": 3.00, "output": 15.00},
    "claude-haiku-3-5": {"input": 0.80, "output": 4.00},
    "claude-opus-4-7": {"input": 15.00, "output": 75.00},
    # DeepSeek
    "deepseek-chat": {"input": 0.14, "output": 0.28},
    "deepseek-reasoner": {"input": 0.55, "output": 2.19},
    "deepseek-v4-pro": {"input": 0.14, "output": 0.28}
}


def calculate_cost(model: str, usage: Usage) -> float | None:
    """Calculate cost in USD for a single API call.

    Args:
        model: Model identifier string (e.g. "gpt-4o", "claude-sonnet-4-6").
        usage: Token usage from the API response.

    Returns:
        Cost in USD, or None if model pricing is unknown.
    """
    pricing = _PRICING.get(model)
    if pricing is None:
        return None

    input_cost = (usage.prompt_tokens / 1_000_000) * pricing["input"]
    output_cost = (usage.completion_tokens / 1_000_000) * pricing["output"]

    return round(input_cost + output_cost, 6)


class CostTracker:
    """Accumulates costs across multiple API calls.

    Usage:
        tracker = CostTracker()
        tracker.record("gpt-4o", usage)
        tracker.record("claude-sonnet-4-6", usage)
        print(tracker.summary())
    """

    def __init__(self) -> None:
        self._total_cost: float = 0.0
        self._by_model: dict[str, float] = {}
        self._call_count: int = 0

    def record(self, model: str, usage: Usage) -> float | None:
        """Record a call and return its cost."""
        cost = calculate_cost(model, usage)
        if cost is not None:
            self._total_cost += cost
            self._by_model[model] = self._by_model.get(model, 0.0) + cost
        self._call_count += 1
        return cost

    @property
    def total_cost(self) -> float:
        return self._total_cost

    def summary(self) -> str:
        lines = [f"Total: ${self._total_cost:.4f} across {self._call_count} calls"]
        for model, cost in sorted(self._by_model.items(), key=lambda x: -x[1]):
            lines.append(f"  {model}: ${cost:.4f}")
        return "\n".join(lines)


def estimate_tokens(text: str) -> int:
    """Rough token estimation without calling a tokenizer.

    English: ~4 characters per token.
    Chinese: ~1.5 characters per token (since each char is ~2-3 tokens).

    For production use, prefer tiktoken for OpenAI models or the
    provider's official tokenizer.
    """
    chinese_chars = sum(1 for c in text if "一" <= c <= "鿿")
    other_chars = len(text) - chinese_chars
    return int(chinese_chars / 1.5 + other_chars / 4)
