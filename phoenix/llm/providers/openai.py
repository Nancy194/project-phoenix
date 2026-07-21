"""OpenAI provider — normalizes OpenAI Chat Completions API into LLMResponse."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Iterator
from typing import Any

import openai
from openai import AsyncOpenAI, OpenAI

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
    StreamChunk,
    ToolCall,
    Usage,
)


class OpenAIProvider(BaseProvider):
    """Provider for OpenAI-compatible APIs (OpenAI, Azure, DeepSeek, local proxies)."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        default_model: str = "gpt-4o",
        max_retries: int = 3,
    ) -> None:
        super().__init__(api_key, base_url, default_model, max_retries)
        self._client = OpenAI(api_key=api_key, base_url=base_url)
        self._async_client = AsyncOpenAI(api_key=api_key, base_url=base_url)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def chat(self, request: LLMRequest) -> LLMResponse:
        return self._call_with_retry(lambda: self._do_chat(request))

    def _do_chat(self, request: LLMRequest) -> LLMResponse:
        kwargs = self._build_request(request)
        raw = self._client.chat.completions.create(**kwargs)
        return self._build_response(raw)

    async def achat(self, request: LLMRequest) -> LLMResponse:
        return await self._acall_with_retry(lambda: self._do_achat(request))

    async def _do_achat(self, request: LLMRequest) -> LLMResponse:
        kwargs = self._build_request(request)
        raw = await self._async_client.chat.completions.create(**kwargs)
        return self._build_response(raw)

    def chat_stream(self, request: LLMRequest) -> Iterator[StreamChunk]:
        kwargs = self._build_request(request)
        kwargs["stream"] = True
        stream = self._client.chat.completions.create(**kwargs)

        model = ""
        for event in stream:
            if not event.choices:
                continue
            delta = event.choices[0].delta
            model = event.model or model

            yield StreamChunk(
                content=delta.content or "",
                finish_reason=event.choices[0].finish_reason,
                model=model,
                usage=None,
            )

    async def achat_stream(self, request: LLMRequest) -> AsyncIterator[StreamChunk]:
        kwargs = self._build_request(request)
        kwargs["stream"] = True
        stream = await self._async_client.chat.completions.create(**kwargs)

        model = ""
        async for event in stream:
            if not event.choices:
                continue
            delta = event.choices[0].delta
            model = event.model or model

            yield StreamChunk(
                content=delta.content or "",
                finish_reason=event.choices[0].finish_reason,
                model=model,
                usage=None,
            )

    # ------------------------------------------------------------------
    # Error handling
    # ------------------------------------------------------------------

    def _classify_error(self, error: Exception) -> str:
        if isinstance(error, (openai.RateLimitError, openai.APITimeoutError, openai.APIConnectionError)):
            return self.RETRYABLE
        return self.FATAL

    def _wrap_error(self, error: Exception) -> ProviderError:
        """Convert an SDK exception into a provider-agnostic PhoenixError."""
        mapping: list[tuple[type[Exception], type[ProviderError]]] = [
            (openai.RateLimitError, ProviderRateLimitError),
            (openai.AuthenticationError, ProviderAuthError),
            (openai.APITimeoutError, ProviderTimeoutError),
            (openai.APIConnectionError, ProviderConnectionError),
        ]
        for sdk_type, phoenix_type in mapping:
            if isinstance(error, sdk_type):
                return phoenix_type(str(error), provider="openai")
        return ProviderError(str(error), provider="openai")

    # ------------------------------------------------------------------
    # Normalization: Phoenix → OpenAI
    # ------------------------------------------------------------------

    def _build_request(self, request: LLMRequest) -> dict[str, Any]:
        """Convert a canonical LLMRequest into OpenAI API kwargs."""
        kwargs: dict[str, Any] = {
            "model": self._resolve_model(request),
            "messages": self._convert_messages(request.messages),
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        if request.tools:
            kwargs["tools"] = [
                {"type": "function", "function": t.model_dump()} for t in request.tools
            ]
        if request.stop:
            kwargs["stop"] = request.stop
        return kwargs

    def _convert_messages(self, messages: list[Message]) -> list[dict[str, Any]]:
        """Convert Phoenix Messages into OpenAI message dicts."""
        result: list[dict[str, Any]] = []
        for msg in messages:
            d: dict[str, Any] = {"role": str(msg.role), "content": msg.content}
            if msg.name:
                d["name"] = msg.name
            if msg.tool_calls:
                d["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": json.dumps(tc.arguments, ensure_ascii=False),
                        },
                    }
                    for tc in msg.tool_calls
                ]
            if msg.tool_call_id:
                d["tool_call_id"] = msg.tool_call_id
            result.append(d)
        return result

    # ------------------------------------------------------------------
    # Normalization: OpenAI → Phoenix
    # ------------------------------------------------------------------

    def _build_response(self, raw: Any) -> LLMResponse:
        """Convert an OpenAI ChatCompletion into a canonical LLMResponse."""
        choice = raw.choices[0]
        msg = choice.message

        tool_calls: list[ToolCall] = []
        if msg.tool_calls:
            tool_calls = [
                ToolCall(
                    id=tc.id,
                    name=tc.function.name,
                    arguments=json.loads(tc.function.arguments),
                )
                for tc in msg.tool_calls
            ]

        usage = None
        if raw.usage:
            usage = Usage(
                prompt_tokens=raw.usage.prompt_tokens,
                completion_tokens=raw.usage.completion_tokens,
                total_tokens=raw.usage.total_tokens,
            )

        return LLMResponse(
            content=msg.content or "",
            model=raw.model,
            finish_reason=choice.finish_reason,
            tool_calls=tool_calls,
            usage=usage,
        )
