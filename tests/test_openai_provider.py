"""Unit tests for OpenAIProvider.

Mock strategy:
- Mock at the SDK layer (openai.OpenAI.chat.completions.create),
  not the HTTP layer (httpx.Client).
- This tests the full conversion pipeline: LLMRequest → API kwargs → LLMResponse.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from phoenix.llm.providers.openai import OpenAIProvider
from phoenix.llm.types import LLMRequest, LLMResponse, Message, Role, ToolCall, ToolDefinition, Usage


@pytest.fixture
def provider() -> OpenAIProvider:
    return OpenAIProvider(api_key="test-key", default_model="gpt-4o")


@pytest.fixture
def simple_request() -> LLMRequest:
    return LLMRequest(
        messages=[Message(role=Role.USER, content="Hello")],
        temperature=0.5,
        max_tokens=100,
    )


# ------------------------------------------------------------------
# _resolve_model
# ------------------------------------------------------------------


class TestResolveModel:
    def test_uses_default_when_request_model_is_none(self, provider):
        req = LLMRequest(messages=[Message(role=Role.USER, content="hi")])
        assert provider._resolve_model(req) == "gpt-4o"

    def test_uses_request_model_when_specified(self, provider):
        req = LLMRequest(messages=[Message(role=Role.USER, content="hi")], model="gpt-4-turbo")
        assert provider._resolve_model(req) == "gpt-4-turbo"


# ------------------------------------------------------------------
# _build_request
# ------------------------------------------------------------------


class TestBuildRequest:
    def test_basic_request_structure(self, provider, simple_request):
        kwargs = provider._build_request(simple_request)

        assert kwargs["model"] == "gpt-4o"
        assert kwargs["temperature"] == 0.5
        assert kwargs["max_tokens"] == 100
        assert "tools" not in kwargs
        assert "stop" not in kwargs

    def test_messages_converted_to_dicts(self, provider, simple_request):
        kwargs = provider._build_request(simple_request)
        msg = kwargs["messages"][0]

        assert msg["role"] == "user"
        assert msg["content"] == "Hello"

    def test_tools_added_when_present(self, provider):
        tool = ToolDefinition(name="search", description="Search", parameters={"type": "object"})
        req = LLMRequest(
            messages=[Message(role=Role.USER, content="hi")],
            tools=[tool],
        )
        kwargs = provider._build_request(req)

        assert "tools" in kwargs
        assert kwargs["tools"][0]["type"] == "function"
        assert kwargs["tools"][0]["function"]["name"] == "search"

    def test_stop_added_when_present(self, provider):
        req = LLMRequest(
            messages=[Message(role=Role.USER, content="hi")],
            stop=["END"],
        )
        kwargs = provider._build_request(req)

        assert kwargs["stop"] == ["END"]

    def test_convert_messages_includes_name(self, provider):
        msg = Message(role=Role.USER, content="hi", name="Alice")
        req = LLMRequest(messages=[msg])
        kwargs = provider._build_request(req)

        assert kwargs["messages"][0]["name"] == "Alice"

    def test_convert_messages_includes_tool_call_id(self, provider):
        msg = Message(role=Role.TOOL, content="result", tool_call_id="call_123")
        req = LLMRequest(messages=[msg])
        kwargs = provider._build_request(req)

        assert kwargs["messages"][0]["tool_call_id"] == "call_123"

    def test_convert_messages_with_tool_calls_serializes_arguments(self, provider):
        tc = ToolCall(id="call_1", name="get_weather", arguments={"city": "北京"})
        msg = Message(role=Role.ASSISTANT, content="", tool_calls=[tc])
        req = LLMRequest(messages=[msg])
        kwargs = provider._build_request(req)

        serialized = kwargs["messages"][0]["tool_calls"][0]
        assert serialized["function"]["arguments"] == '{"city": "北京"}'


# ------------------------------------------------------------------
# _build_response
# ------------------------------------------------------------------


class TestBuildResponse:
    def test_basic_response(self, provider):
        raw = MagicMock()
        raw.choices = [MagicMock()]
        raw.choices[0].message.content = "Hello, world!"
        raw.choices[0].message.tool_calls = None
        raw.choices[0].finish_reason = "stop"
        raw.model = "gpt-4o"
        raw.usage.prompt_tokens = 10
        raw.usage.completion_tokens = 5
        raw.usage.total_tokens = 15

        response = provider._build_response(raw)

        assert isinstance(response, LLMResponse)
        assert response.content == "Hello, world!"
        assert response.model == "gpt-4o"
        assert response.finish_reason == "stop"
        assert response.tool_calls == []
        assert response.usage == Usage(prompt_tokens=10, completion_tokens=5, total_tokens=15)

    def test_response_with_none_content(self, provider):
        raw = MagicMock()
        raw.choices = [MagicMock()]
        raw.choices[0].message.content = None
        raw.choices[0].message.tool_calls = None
        raw.choices[0].finish_reason = "tool_calls"
        raw.model = "gpt-4o"
        raw.usage = None

        response = provider._build_response(raw)

        assert response.content == ""
        assert response.usage is None

    def test_response_with_tool_calls(self, provider):
        raw = MagicMock()
        raw.choices = [MagicMock()]
        raw.choices[0].message.content = None
        tc_mock = MagicMock()
        tc_mock.id = "call_abc"
        tc_mock.function.name = "get_weather"
        tc_mock.function.arguments = '{"city": "Beijing"}'
        raw.choices[0].message.tool_calls = [tc_mock]
        raw.choices[0].finish_reason = "tool_calls"
        raw.model = "gpt-4o"
        raw.usage = None

        response = provider._build_response(raw)

        assert len(response.tool_calls) == 1
        assert response.tool_calls[0].id == "call_abc"
        assert response.tool_calls[0].name == "get_weather"
        assert response.tool_calls[0].arguments == {"city": "Beijing"}


# ------------------------------------------------------------------
# chat() integration (mocked SDK call)
# ------------------------------------------------------------------


class TestChatIntegration:
    def test_chat_returns_llm_response(self, provider, simple_request):
        with patch.object(provider._client.chat.completions, "create") as mock_create:
            mock_response = MagicMock()
            mock_response.choices = [MagicMock()]
            mock_response.choices[0].message.content = "Hi there!"
            mock_response.choices[0].message.tool_calls = None
            mock_response.choices[0].finish_reason = "stop"
            mock_response.model = "gpt-4o"
            mock_response.usage.prompt_tokens = 5
            mock_response.usage.completion_tokens = 3
            mock_response.usage.total_tokens = 8
            mock_create.return_value = mock_response

            response = provider.chat(simple_request)

            assert isinstance(response, LLMResponse)
            assert response.content == "Hi there!"
            mock_create.assert_called_once()
