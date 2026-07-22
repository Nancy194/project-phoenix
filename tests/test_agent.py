"""Unit tests for Agent loop."""

from __future__ import annotations

from unittest.mock import MagicMock

from phoenix.agent.loop import Agent
from phoenix.agent.tool import Tool, ToolExecutor
from phoenix.llm.types import LLMResponse, Message, Role, ToolCall


def make_response(
    content: str = "",
    tool_calls: list[ToolCall] | None = None,
    model: str = "test",
) -> LLMResponse:
    return LLMResponse(content=content, model=model, tool_calls=tool_calls or [])


WEATHER_SCHEMA = {
    "type": "object",
    "properties": {"city": {"type": "string"}},
    "required": ["city"],
}


def get_weather(city: str) -> str:
    return f"{city}: 22°C, sunny"


class TestAgent:
    def test_direct_answer_no_tools(self):
        """Without tools, agent is a pass-through to LLM."""
        llm = MagicMock()
        llm.chat.return_value = make_response(content="Hello, I'm an AI.")
        executor = ToolExecutor()
        agent = Agent(llm, executor)

        response = agent.run("Hi!")

        assert response.content == "Hello, I'm an AI."
        assert not response.tool_calls

    def test_single_tool_call(self):
        """Agent calls a tool, feeds result back, returns final answer."""
        llm = MagicMock()
        llm.chat.side_effect = [
            make_response(
                tool_calls=[
                    ToolCall(id="c1", name="get_weather", arguments={"city": "Beijing"})
                ]
            ),
            make_response(content="Beijing is 22°C and sunny today."),
        ]
        executor = ToolExecutor()
        executor.register(
            Tool(
                name="get_weather",
                description="Get weather",
                parameters=WEATHER_SCHEMA,
                fn=get_weather,
            )
        )
        agent = Agent(llm, executor)

        response = agent.run("What's the weather in Beijing?")

        assert response.content == "Beijing is 22°C and sunny today."
        assert llm.chat.call_count == 2

    def test_multi_turn_tool_calls(self):
        """Agent can call different tools across iterations."""
        llm = MagicMock()
        llm.chat.side_effect = [
            make_response(
                tool_calls=[
                    ToolCall(id="c1", name="get_weather", arguments={"city": "Beijing"})
                ]
            ),
            make_response(
                tool_calls=[
                    ToolCall(id="c2", name="get_weather", arguments={"city": "Shanghai"})
                ]
            ),
            make_response(content="Beijing is 22°C, Shanghai is 25°C."),
        ]
        executor = ToolExecutor()
        executor.register(
            Tool(
                name="get_weather",
                description="Get weather",
                parameters=WEATHER_SCHEMA,
                fn=get_weather,
            )
        )
        agent = Agent(llm, executor)

        response = agent.run("Compare Beijing and Shanghai weather")

        assert "22°C" in response.content
        assert llm.chat.call_count == 3

    def test_max_iterations_stops_loop(self):
        """Agent stops after max_iterations even if LLM keeps calling tools."""
        llm = MagicMock()
        # Always return a tool call — would loop forever without safety limit
        llm.chat.return_value = make_response(
            tool_calls=[
                ToolCall(id="c1", name="get_weather", arguments={"city": "Beijing"})
            ]
        )
        executor = ToolExecutor()
        executor.register(
            Tool(
                name="get_weather",
                description="Get weather",
                parameters=WEATHER_SCHEMA,
                fn=get_weather,
            )
        )
        agent = Agent(llm, executor, max_iterations=3)

        response = agent.run("Weather?")

        # Should stop after 3 calls, returning last response (with tool_calls)
        assert llm.chat.call_count == 3
        assert response.tool_calls  # last response still has tool_calls

    def test_tool_error_is_fed_back(self):
        """When tool execution fails, error is reported to LLM."""
        llm = MagicMock()
        llm.chat.side_effect = [
            make_response(
                tool_calls=[
                    ToolCall(
                        id="c1", name="risky_tool", arguments={"input": "bad"}
                    )
                ]
            ),
            make_response(content="The tool failed, so I'll answer without it."),
        ]

        def failing_tool(input: str) -> str:
            raise ValueError("Something went wrong")

        executor = ToolExecutor()
        executor.register(
            Tool(
                name="risky_tool",
                description="A tool that fails",
                parameters={
                    "type": "object",
                    "properties": {"input": {"type": "string"}},
                    "required": ["input"],
                },
                fn=failing_tool,
            )
        )
        agent = Agent(llm, executor)

        response = agent.run("Try the risky tool")

        # Second call should receive error message in context
        second_call_messages = llm.chat.call_args_list[1][0][0].messages
        tool_messages = [m for m in second_call_messages if m.role == Role.TOOL]
        assert len(tool_messages) == 1
        assert "Error" in tool_messages[0].content
        assert "Something went wrong" in tool_messages[0].content
        assert response.content == "The tool failed, so I'll answer without it."

    def test_message_history_accumulates(self):
        """Messages grow correctly: user → assistant+tool_calls → tool_result → ..."""
        llm = MagicMock()
        llm.chat.side_effect = [
            make_response(
                tool_calls=[
                    ToolCall(id="c1", name="get_weather", arguments={"city": "Tokyo"})
                ]
            ),
            make_response(content="Done."),
        ]
        executor = ToolExecutor()
        executor.register(
            Tool(
                name="get_weather",
                description="Get weather",
                parameters=WEATHER_SCHEMA,
                fn=get_weather,
            )
        )
        agent = Agent(llm, executor)

        agent.run("Weather in Tokyo?")

        # Check the second request's message history
        final_messages = llm.chat.call_args_list[1][0][0].messages
        roles = [m.role for m in final_messages]
        assert roles == [Role.USER, Role.ASSISTANT, Role.TOOL]
        assert final_messages[1].tool_calls[0].name == "get_weather"
        assert "Tokyo: 22°C" in final_messages[2].content
