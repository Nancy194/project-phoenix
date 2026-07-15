"""Unit tests for AnthropicProvider.

Mock strategy:
- Mock at the SDK layer (anthropic.Anthropic.messages.create),
  not the HTTP layer.
- Focus on Anthropic-specific conversion logic: system extraction,
  tool format conversion, content block assembly/disassembly.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from phoenix.llm.providers.anthropic import AnthropicProvider
from phoenix.llm.types import LLMRequest, LLMResponse, Message, Role, ToolCall, ToolDefinition, Usage


@pytest.fixture
def provider() -> AnthropicProvider:
    return AnthropicProvider(api_key="test-key", default_model="claude-sonnet-4-6")


@pytest.fixture
def simple_request() -> LLMRequest:
    return LLMRequest(
        messages=[Message(role=Role.USER, content="Hello")],
        temperature=0.5,
        max_tokens=100,
    )


# ------------------------------------------------------------------
# _extract_system
# ------------------------------------------------------------------


class TestExtractSystem:
    def test_single_system_message_extracted(self, provider):
        messages = [
            Message(role=Role.SYSTEM, content="Be helpful."),
            Message(role=Role.USER, content="Hello"),
        ]
        system, conv = provider._extract_system(messages)

        assert system == "Be helpful."
        assert len(conv) == 1
        assert conv[0].role == Role.USER

    def test_multiple_system_messages_concatenated(self, provider):
        messages = [
            Message(role=Role.SYSTEM, content="Be helpful."),
            Message(role=Role.SYSTEM, content="Be concise."),
            Message(role=Role.USER, content="Hello"),
        ]
        system, conv = provider._extract_system(messages)

        assert system == "Be helpful.\nBe concise."
        assert len(conv) == 1

    def test_no_system_message_returns_none(self, provider):
        messages = [Message(role=Role.USER, content="Hello")]
        system, conv = provider._extract_system(messages)

        assert system is None
        assert len(conv) == 1


# ------------------------------------------------------------------
# _convert_tools
# ------------------------------------------------------------------


class TestConvertTools:
    def test_parameters_renamed_to_input_schema(self, provider):
        tool = ToolDefinition(
            name="search",
            description="Search the web",
            parameters={"type": "object", "properties": {"q": {"type": "string"}}},
        )
        result = provider._convert_tools([tool])

        assert result[0]["name"] == "search"
        assert result[0]["input_schema"] == tool.parameters
        assert "parameters" not in result[0]


# ------------------------------------------------------------------
# _build_assistant_message
# ------------------------------------------------------------------


class TestBuildAssistantMessage:
    def test_text_only(self, provider):
        msg = Message(role=Role.ASSISTANT, content="Hello, user!")
        result = provider._build_assistant_message(msg)

        assert result["role"] == "assistant"
        assert result["content"] == "Hello, user!"

    def test_empty_content_defaults_to_empty_string(self, provider):
        msg = Message(role=Role.ASSISTANT, content="")
        result = provider._build_assistant_message(msg)

        assert result["content"] == ""

    def test_tool_calls_only(self, provider):
        tc = ToolCall(id="call_1", name="get_weather", arguments={"city": "北京"})
        msg = Message(role=Role.ASSISTANT, content="", tool_calls=[tc])
        result = provider._build_assistant_message(msg)

        assert isinstance(result["content"], list)
        assert len(result["content"]) == 1
        assert result["content"][0]["type"] == "tool_use"
        assert result["content"][0]["name"] == "get_weather"
        assert result["content"][0]["input"] == {"city": "北京"}

    def test_text_plus_tool_calls(self, provider):
        tc = ToolCall(id="call_1", name="get_weather", arguments={"city": "北京"})
        msg = Message(role=Role.ASSISTANT, content="Let me check.", tool_calls=[tc])
        result = provider._build_assistant_message(msg)

        assert isinstance(result["content"], list)
        assert len(result["content"]) == 2
        assert result["content"][0]["type"] == "text"
        assert result["content"][0]["text"] == "Let me check."
        assert result["content"][1]["type"] == "tool_use"


# ------------------------------------------------------------------
# _convert_single_message
# ------------------------------------------------------------------


class TestConvertSingleMessage:
    def test_user_message(self, provider):
        msg = Message(role=Role.USER, content="Hello")
        result = provider._convert_single_message(msg)

        assert result == {"role": "user", "content": "Hello"}

    def test_tool_result_becomes_user_role(self, provider):
        msg = Message(role=Role.TOOL, content="35°C", tool_call_id="call_abc")
        result = provider._convert_single_message(msg)

        assert result["role"] == "user"
        assert result["content"][0]["type"] == "tool_result"
        assert result["content"][0]["tool_use_id"] == "call_abc"
        assert result["content"][0]["content"] == "35°C"


# ------------------------------------------------------------------
# _build_request
# ------------------------------------------------------------------


class TestBuildRequest:
    def test_system_extracted_to_top_level(self, provider):
        req = LLMRequest(
            messages=[
                Message(role=Role.SYSTEM, content="You are helpful."),
                Message(role=Role.USER, content="Hello"),
            ],
        )
        kwargs = provider._build_request(req)

        assert kwargs["system"] == "You are helpful."
        assert len(kwargs["messages"]) == 1

    def test_stop_becomes_stop_sequences(self, provider, simple_request):
        req = LLMRequest(
            messages=simple_request.messages,
            stop=["END"],
        )
        kwargs = provider._build_request(req)

        assert kwargs["stop_sequences"] == ["END"]


# ------------------------------------------------------------------
# _build_response
# ------------------------------------------------------------------


class TestBuildResponse:
    def test_text_block(self, provider):
        raw = MagicMock()
        text_block = MagicMock()
        text_block.type = "text"
        text_block.text = "Hello, world!"
        raw.content = [text_block]
        raw.model = "claude-sonnet-4-6"
        raw.stop_reason = "end_turn"
        raw.usage.input_tokens = 10
        raw.usage.output_tokens = 5

        response = provider._build_response(raw)

        assert isinstance(response, LLMResponse)
        assert response.content == "Hello, world!"
        assert response.finish_reason == "end_turn"
        assert response.usage == Usage(prompt_tokens=10, completion_tokens=5, total_tokens=15)

    def test_tool_use_block(self, provider):
        raw = MagicMock()
        tool_block = MagicMock()
        tool_block.type = "tool_use"
        tool_block.id = "tool_123"
        tool_block.name = "get_weather"
        tool_block.input = {"city": "Beijing"}
        raw.content = [tool_block]
        raw.model = "claude-sonnet-4-6"
        raw.stop_reason = "tool_use"
        raw.usage.input_tokens = 5
        raw.usage.output_tokens = 10

        response = provider._build_response(raw)

        assert response.content == ""
        assert len(response.tool_calls) == 1
        assert response.tool_calls[0].name == "get_weather"
        assert response.tool_calls[0].arguments == {"city": "Beijing"}
        assert response.finish_reason == "tool_use"

    def test_mixed_text_and_tool_use(self, provider):
        raw = MagicMock()
        text_block = MagicMock()
        text_block.type = "text"
        text_block.text = "Let me check."
        tool_block = MagicMock()
        tool_block.type = "tool_use"
        tool_block.id = "tool_123"
        tool_block.name = "get_weather"
        tool_block.input = {"city": "Beijing"}
        raw.content = [text_block, tool_block]
        raw.model = "claude-sonnet-4-6"
        raw.stop_reason = "tool_use"
        raw.usage = None

        response = provider._build_response(raw)

        assert response.content == "Let me check."
        assert len(response.tool_calls) == 1


# ------------------------------------------------------------------
# chat() integration (mocked SDK call)
# ------------------------------------------------------------------


class TestChatIntegration:
    def test_chat_returns_llm_response(self, provider, simple_request):
        with patch.object(provider._client.messages, "create") as mock_create:
            mock_response = MagicMock()
            text_block = MagicMock()
            text_block.type = "text"
            text_block.text = "Hi there!"
            mock_response.content = [text_block]
            mock_response.model = "claude-sonnet-4-6"
            mock_response.stop_reason = "end_turn"
            mock_response.usage.input_tokens = 5
            mock_response.usage.output_tokens = 3
            mock_create.return_value = mock_response

            response = provider.chat(simple_request)

            assert isinstance(response, LLMResponse)
            assert response.content == "Hi there!"
            mock_create.assert_called_once()
