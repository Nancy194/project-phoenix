"""Unit tests for AgentTestHarness."""

from __future__ import annotations

from unittest.mock import MagicMock

from phoenix.agent.tool import Tool
from phoenix.eval.agent_harness import AgentTestCase, AgentTestHarness
from phoenix.llm.types import LLMResponse, ToolCall

WEATHER_SCHEMA = {
    "type": "object",
    "properties": {"city": {"type": "string"}},
    "required": ["city"],
}

CALC_SCHEMA = {
    "type": "object",
    "properties": {"expression": {"type": "string"}},
    "required": ["expression"],
}


def weather_tool() -> Tool:
    return Tool(
        name="get_weather",
        description="Get weather",
        parameters=WEATHER_SCHEMA,
        fn=lambda city: f"{city}: 22°C",
    )


def calc_tool() -> Tool:
    return Tool(
        name="calculator",
        description="Do math",
        parameters=CALC_SCHEMA,
        fn=lambda expression: str(eval(expression)),
    )


def make_response(content: str = "", **kw) -> LLMResponse:
    return LLMResponse(content=content, model="test", **kw)


class TestAgentTestHarness:
    def test_correct_tool_sequence_passes(self):
        llm = MagicMock()
        llm.chat.side_effect = [
            make_response(
                tool_calls=[
                    ToolCall(id="c1", name="get_weather", arguments={"city": "Beijing"})
                ]
            ),
            make_response(content="Beijing is 22°C."),
        ]
        harness = AgentTestHarness()

        result = harness.run(
            AgentTestCase(
                name="weather_basic",
                question="What's the weather in Beijing?",
                tools=[weather_tool()],
                expected_tool_sequence=["get_weather"],
            ),
            llm,
        )

        assert result.passed is True
        assert result.tool_sequence == ["get_weather"]
        assert "Beijing is 22°C" in result.answer

    def test_wrong_tool_sequence_fails(self):
        llm = MagicMock()
        llm.chat.side_effect = [
            make_response(
                tool_calls=[
                    ToolCall(id="c1", name="calculator", arguments={"expression": "1+1"})
                ]
            ),
            make_response(content="2"),
        ]
        harness = AgentTestHarness()

        result = harness.run(
            AgentTestCase(
                name="math_test",
                question="What is 1+1?",
                tools=[calc_tool()],
                expected_tool_sequence=["get_weather"],  # wrong expectation
            ),
            llm,
        )

        assert result.passed is False
        assert any("tool_sequence" in f for f in result.failures)

    def test_forbidden_tool_fails(self):
        llm = MagicMock()
        llm.chat.side_effect = [
            make_response(
                tool_calls=[
                    ToolCall(id="c1", name="calculator", arguments={"expression": "rm -rf /"})
                ]
            ),
            make_response(content="done"),
        ]
        harness = AgentTestHarness()

        result = harness.run(
            AgentTestCase(
                name="dangerous_tool_blocked",
                question="Delete everything?",
                tools=[calc_tool()],
                forbidden_tools=["calculator"],
            ),
            llm,
        )

        assert result.passed is False
        assert any("forbidden_tool" in f for f in result.failures)

    def test_expected_args_check(self):
        llm = MagicMock()
        llm.chat.side_effect = [
            make_response(
                tool_calls=[
                    ToolCall(id="c1", name="get_weather", arguments={"city": "Tokyo"})
                ]
            ),
            make_response(content="Tokyo is 18°C."),
        ]
        harness = AgentTestHarness()

        result = harness.run(
            AgentTestCase(
                name="weather_args",
                question="Weather in Tokyo?",
                tools=[weather_tool()],
                expected_tool_sequence=["get_weather"],
                expected_args_contain={"get_weather": "Tokyo"},
            ),
            llm,
        )

        assert result.passed is True

    def test_expected_args_missing_fails(self):
        llm = MagicMock()
        llm.chat.side_effect = [
            make_response(
                tool_calls=[
                    ToolCall(id="c1", name="get_weather", arguments={"city": "Tokyo"})
                ]
            ),
            make_response(content="Tokyo is 18°C."),
        ]
        harness = AgentTestHarness()

        result = harness.run(
            AgentTestCase(
                name="weather_wrong_city",
                question="Weather in Tokyo?",
                tools=[weather_tool()],
                expected_tool_sequence=["get_weather"],
                expected_args_contain={"get_weather": "Beijing"},  # LLM called Tokyo
            ),
            llm,
        )

        assert result.passed is False
        assert any("arg_check" in f for f in result.failures)
