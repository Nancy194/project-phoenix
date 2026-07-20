"""LLM Facade — the single entry point for the entire platform.

This is what users interact with. They don't need to know about
BaseProvider, registry, retry, or cost tracking.

Usage:
    from phoenix import LLM

    llm = LLM("openai")
    response = llm.chat("Hello, world!")
    print(response.content)
    print(llm.total_cost)
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator

from phoenix.llm.cost import CostTracker
from phoenix.llm.registry import create_provider
from phoenix.llm.types import LLMRequest, LLMResponse, Message, Role, StreamChunk


class LLM:
    """High-level LLM interface.

    Wraps provider creation, retry, and cost tracking into
    a single object that users interact with.

    Args:
        provider: Provider name ("openai", "anthropic") or None for default.
    """

    def __init__(self, provider: str | None = None) -> None:
        self._provider = create_provider(provider)
        self._tracker = CostTracker()
        self._provider_name = provider or "default"

    def chat(self, prompt: str | LLMRequest) -> LLMResponse:
        """Send a prompt or request to the LLM.

        Args:
            prompt: Either a plain string (convenience) or an LLMRequest (full control).

        Returns:
            LLMResponse with content, model, usage, and cost info.
        """
        if isinstance(prompt, str):
            request = LLMRequest(
                messages=[Message(role=Role.USER, content=prompt)]
            )
        else:
            request = prompt

        response = self._provider.chat(request)

        if response.usage:
            self._tracker.record(response.model, response.usage)

        return response

    def chat_stream(self, prompt: str | LLMRequest) -> Iterator[StreamChunk]:
        """Send a prompt and yield response chunks as they arrive.

        Usage:
            for chunk in llm.chat_stream("Tell me a story"):
                print(chunk.content, end="", flush=True)
        """
        if isinstance(prompt, str):
            request = LLMRequest(
                messages=[Message(role=Role.USER, content=prompt)]
            )
        else:
            request = prompt

        yield from self._provider.chat_stream(request)

    async def achat(self, prompt: str | LLMRequest) -> LLMResponse:
        """Async version of chat()."""
        if isinstance(prompt, str):
            request = LLMRequest(
                messages=[Message(role=Role.USER, content=prompt)]
            )
        else:
            request = prompt

        response = await self._provider.achat(request)

        if response.usage:
            self._tracker.record(response.model, response.usage)

        return response

    async def achat_stream(self, prompt: str | LLMRequest) -> AsyncIterator[StreamChunk]:
        """Async version of chat_stream()."""
        if isinstance(prompt, str):
            request = LLMRequest(
                messages=[Message(role=Role.USER, content=prompt)]
            )
        else:
            request = prompt

        async for chunk in self._provider.achat_stream(request):
            yield chunk

    @property
    def total_cost(self) -> float:
        """Total USD cost of all calls made through this instance."""
        return self._tracker.total_cost

    @property
    def call_count(self) -> int:
        """Total number of calls made through this instance."""
        return self._tracker._call_count

    def cost_summary(self) -> str:
        """Human-readable cost breakdown."""
        return self._tracker.summary()
