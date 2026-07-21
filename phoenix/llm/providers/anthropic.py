"""Anthropic provider — normalizes Anthropic Messages API into LLMResponse.

Key differences from OpenAI that this provider handles:
1. System prompt → top-level `system` param (not in messages list)
2. Tool definitions → `input_schema` (not `parameters`)
3. Assistant tool calls → content blocks with type="tool_use"
4. Tool results → role="user" with type="tool_result" (not role="tool")
5. Response content → list of blocks (TextBlock / ToolUseBlock)
6. Token counts → input_tokens / output_tokens (not prompt_tokens / completion_tokens)
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from typing import Any

import anthropic as anthropic_sdk
from anthropic import Anthropic, AsyncAnthropic

from phoenix.llm.base import BaseProvider
from phoenix.llm.errors import (
    ProviderAuthError,
    ProviderConnectionError,
    ProviderError,
    ProviderRateLimitError,
    ProviderTimeoutError,
)
from phoenix.llm.types import (
    LLMRequest,
    LLMResponse,
    Message,
    Role,
    StreamChunk,
    ToolCall,
    Usage,
)


class AnthropicProvider(BaseProvider):
    """Provider for Anthropic Messages API."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.anthropic.com",
        default_model: str = "claude-sonnet-4-6",
        max_retries: int = 3,
    ) -> None:
        super().__init__(api_key, base_url, default_model, max_retries)
        self._client = Anthropic(api_key=api_key, base_url=base_url)
        self._async_client = AsyncAnthropic(api_key=api_key, base_url=base_url)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def chat(self, request: LLMRequest) -> LLMResponse:
        return self._call_with_retry(lambda: self._do_chat(request))

    def _do_chat(self, request: LLMRequest) -> LLMResponse:
        kwargs = self._build_request(request)
        raw = self._client.messages.create(**kwargs)
        return self._build_response(raw)

    async def achat(self, request: LLMRequest) -> LLMResponse:
        return await self._acall_with_retry(lambda: self._do_achat(request))

    async def _do_achat(self, request: LLMRequest) -> LLMResponse:
        kwargs = self._build_request(request)
        raw = await self._async_client.messages.create(**kwargs)
        return self._build_response(raw)

    def chat_stream(self, request: LLMRequest) -> Iterator[StreamChunk]:
        kwargs = self._build_request(request)
        kwargs["stream"] = True

        with self._client.messages.stream(**kwargs) as stream:
            model = ""
            for event in stream:
                if event.type == "content_block_delta":
                    model = stream.current_message_snapshot.model or model
                    yield StreamChunk(
                        content=event.delta.text,
                        model=model,
                    )
                elif event.type == "message_stop":
                    yield StreamChunk(
                        finish_reason=stream.current_message_snapshot.stop_reason,
                        model=model,
                    )

    async def achat_stream(self, request: LLMRequest) -> AsyncIterator[StreamChunk]:
        kwargs = self._build_request(request)
        kwargs["stream"] = True

        async with self._async_client.messages.stream(**kwargs) as stream:
            model = ""
            async for event in stream:
                if event.type == "content_block_delta":
                    model = stream.current_message_snapshot.model or model
                    yield StreamChunk(
                        content=event.delta.text,
                        model=model,
                    )
                elif event.type == "message_stop":
                    yield StreamChunk(
                        finish_reason=stream.current_message_snapshot.stop_reason,
                        model=model,
                    )

    # ------------------------------------------------------------------
    # Error handling
    # ------------------------------------------------------------------

    def _classify_error(self, error: Exception) -> str:
        if isinstance(error, (anthropic_sdk.RateLimitError, anthropic_sdk.APITimeoutError, anthropic_sdk.APIConnectionError)):
            return self.RETRYABLE
        return self.FATAL

    def _wrap_error(self, error: Exception) -> ProviderError:
        """Convert an SDK exception into a provider-agnostic PhoenixError."""
        mapping: list[tuple[type[Exception], type[ProviderError]]] = [
            (anthropic_sdk.RateLimitError, ProviderRateLimitError),
            (anthropic_sdk.AuthenticationError, ProviderAuthError),
            (anthropic_sdk.APITimeoutError, ProviderTimeoutError),
            (anthropic_sdk.APIConnectionError, ProviderConnectionError),
        ]
        for sdk_type, phoenix_type in mapping:
            if isinstance(error, sdk_type):
                return phoenix_type(str(error), provider="anthropic")
        return ProviderError(str(error), provider="anthropic")

    # ------------------------------------------------------------------
    # Normalization: Phoenix → Anthropic
    # ------------------------------------------------------------------

    def _build_request(self, request: LLMRequest) -> dict[str, Any]:
        system, messages = self._extract_system(request.messages)
        kwargs: dict[str, Any] = {
            "model": self._resolve_model(request),
            "messages": self._convert_messages(messages),
            "max_tokens": request.max_tokens,
        }
        if system:
            kwargs["system"] = system
        if request.temperature is not None:
            kwargs["temperature"] = request.temperature
        if request.stop:
            kwargs["stop_sequences"] = request.stop
        if request.tools:
            kwargs["tools"] = self._convert_tools(request.tools)
        return kwargs

    def _extract_system(self, messages: list[Message]) -> tuple[str | None, list[Message]]:
        """Extract system messages — Anthropic expects `system` as top-level param."""
        system_parts: list[str] = []
        conversation: list[Message] = []
        for msg in messages:
            if msg.role == Role.SYSTEM:
                system_parts.append(msg.content)
            else:
                conversation.append(msg)
        system = "\n".join(system_parts) if system_parts else None
        return system, conversation

    def _convert_tools(self, tools: Any) -> list[dict[str, Any]]:
        """Phoenix ToolDefinition → Anthropic tool format (parameters → input_schema)."""
        return [
            {"name": t.name, "description": t.description, "input_schema": t.parameters}
            for t in tools
        ]

    def _convert_messages(self, messages: list[Message]) -> list[dict[str, Any]]:
        return [self._convert_single_message(msg) for msg in messages]

    def _convert_single_message(self, msg: Message) -> dict[str, Any]:
        if msg.role == Role.USER:
            return {"role": "user", "content": msg.content}

        elif msg.role == Role.ASSISTANT:
            return self._build_assistant_message(msg)

        elif msg.role == Role.TOOL:
            # Anthropic treats tool results as "user" messages with tool_result blocks
            return {
                "role": "user",
                "content": [
                    {"type": "tool_result", "tool_use_id": msg.tool_call_id, "content": msg.content}
                ],
            }

        raise ValueError(f"Unexpected message role: {msg.role}")

    def _build_assistant_message(self, msg: Message) -> dict[str, Any]:
        """Build an Anthropic assistant message.

        If tool_calls exist, content becomes a list of blocks:
        [text_block?, tool_use_block, ...]
        """
        if msg.tool_calls:
            blocks: list[dict[str, Any]] = []
            if msg.content:
                blocks.append({"type": "text", "text": msg.content})
            for tc in msg.tool_calls:
                blocks.append({
                    "type": "tool_use",
                    "id": tc.id,
                    "name": tc.name,
                    "input": tc.arguments,
                })
            return {"role": "assistant", "content": blocks}
        return {"role": "assistant", "content": msg.content or ""}

    # ------------------------------------------------------------------
    # Normalization: Anthropic → Phoenix
    # ------------------------------------------------------------------

    def _build_response(self, raw: Any) -> LLMResponse:
        """Convert Anthropic Message → canonical LLMResponse.

        Anthropic returns content as a list of blocks (text / tool_use).
        We split them into content (text) and tool_calls.
        """
        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []

        for block in raw.content:
            if block.type == "text":
                text_parts.append(block.text)
            elif block.type == "tool_use":
                tool_calls.append(ToolCall(
                    id=block.id,
                    name=block.name,
                    arguments=block.input,
                ))

        usage = None
        if raw.usage:
            usage = Usage(
                prompt_tokens=raw.usage.input_tokens,
                completion_tokens=raw.usage.output_tokens,
                total_tokens=raw.usage.input_tokens + raw.usage.output_tokens,
            )

        return LLMResponse(
            content="".join(text_parts),
            model=raw.model,
            finish_reason=raw.stop_reason or None,
            tool_calls=tool_calls,
            usage=usage,
        )
