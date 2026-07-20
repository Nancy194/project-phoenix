"""Unit tests for chat_stream() on both providers."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from phoenix.llm.providers.openai import OpenAIProvider
from phoenix.llm.types import LLMRequest, Message, Role, StreamChunk


@pytest.fixture
def provider() -> OpenAIProvider:
    return OpenAIProvider(api_key="fake")


@pytest.fixture
def simple_request() -> LLMRequest:
    return LLMRequest(messages=[Message(role=Role.USER, content="Hello")])


class TestOpenAIStreaming:
    def test_yields_chunks(self, provider, simple_request):
        with patch.object(provider._client.chat.completions, "create") as mock_create:
            # Simulate 3 stream events
            event1 = MagicMock()
            event1.choices = [MagicMock()]
            event1.choices[0].delta.content = "Hello"
            event1.choices[0].finish_reason = None
            event1.model = "gpt-4o"

            event2 = MagicMock()
            event2.choices = [MagicMock()]
            event2.choices[0].delta.content = " world"
            event2.choices[0].finish_reason = None
            event2.model = "gpt-4o"

            event3 = MagicMock()
            event3.choices = [MagicMock()]
            event3.choices[0].delta.content = ""
            event3.choices[0].finish_reason = "stop"
            event3.model = "gpt-4o"

            mock_create.return_value = [event1, event2, event3]

            chunks = list(provider.chat_stream(simple_request))

            assert len(chunks) == 3
            assert chunks[0].content == "Hello"
            assert chunks[0].finish_reason is None
            assert chunks[1].content == " world"
            assert chunks[2].finish_reason == "stop"

    def test_empty_choice_skipped(self, provider, simple_request):
        with patch.object(provider._client.chat.completions, "create") as mock_create:
            empty = MagicMock()
            empty.choices = []

            text_event = MagicMock()
            text_event.choices = [MagicMock()]
            text_event.choices[0].delta.content = "Hi"
            text_event.choices[0].finish_reason = "stop"
            text_event.model = "gpt-4o"

            mock_create.return_value = [empty, text_event]

            chunks = list(provider.chat_stream(simple_request))
            assert len(chunks) == 1
            assert chunks[0].content == "Hi"

    def test_stream_flag_set(self, provider, simple_request):
        with patch.object(provider._client.chat.completions, "create") as mock_create:
            mock_create.return_value = []
            list(provider.chat_stream(simple_request))

            call_kwargs = mock_create.call_args[1]
            assert call_kwargs["stream"] is True

    def test_returns_stream_chunk_objects(self, provider, simple_request):
        with patch.object(provider._client.chat.completions, "create") as mock_create:
            event = MagicMock()
            event.choices = [MagicMock()]
            event.choices[0].delta.content = "test"
            event.choices[0].finish_reason = None
            event.model = "gpt-4o"
            mock_create.return_value = [event]

            for chunk in provider.chat_stream(simple_request):
                assert isinstance(chunk, StreamChunk)
