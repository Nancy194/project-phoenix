"""Unit tests for Tool and ToolExecutor."""

from __future__ import annotations

import pytest

from phoenix.agent.tool import Tool, ToolExecutor, tool
from phoenix.llm.types import ToolCall

WEATHER_SCHEMA = {
    "type": "object",
    "properties": {
        "city": {"type": "string", "description": "City name"},
    },
    "required": ["city"],
}


def get_weather(city: str) -> str:
    return f"{city}: 22°C, sunny"


class TestTool:
    def test_callable_delegates_to_function(self):
        t = Tool(
            name="get_weather",
            description="Get weather",
            parameters=WEATHER_SCHEMA,
            fn=get_weather,
        )
        result = t(city="Beijing")
        assert result == "Beijing: 22°C, sunny"

    def test_to_definition_produces_correct_schema(self):
        t = Tool(
            name="get_weather",
            description="Get weather for a city",
            parameters=WEATHER_SCHEMA,
            fn=get_weather,
        )
        d = t.to_definition()
        assert d.name == "get_weather"
        assert d.description == "Get weather for a city"
        assert d.parameters == WEATHER_SCHEMA

    def test_decorator_returns_tool_instance(self):
        decorated = tool(
            name="get_weather",
            description="Get weather",
            parameters=WEATHER_SCHEMA,
        )(get_weather)

        assert isinstance(decorated, Tool)
        assert decorated.name == "get_weather"
        assert decorated(city="Shenzhen") == "Shenzhen: 22°C, sunny"


class TestToolExecutor:
    def test_execute_runs_tool_and_returns_string(self):
        t = Tool(
            name="get_weather",
            description="Get weather",
            parameters=WEATHER_SCHEMA,
            fn=get_weather,
        )
        executor = ToolExecutor()
        executor.register(t)

        result = executor.execute(
            ToolCall(id="call_1", name="get_weather", arguments={"city": "Tokyo"})
        )

        assert result == "Tokyo: 22°C, sunny"
        assert isinstance(result, str)

    def test_execute_unknown_tool_raises_keyerror(self):
        executor = ToolExecutor()
        with pytest.raises(KeyError):
            executor.execute(
                ToolCall(id="c1", name="nonexistent", arguments={})
            )

    def test_definitions_returns_all_registered_tools(self):
        weather = Tool(
            name="get_weather",
            description="Get weather",
            parameters=WEATHER_SCHEMA,
            fn=get_weather,
        )

        def calc(expression: str) -> int:
            return eval(expression)

        calculator = Tool(
            name="calculator",
            description="Do math",
            parameters={
                "type": "object",
                "properties": {"expression": {"type": "string"}},
                "required": ["expression"],
            },
            fn=calc,
        )

        executor = ToolExecutor()
        executor.register(weather)
        executor.register(calculator)

        defs = executor.definitions
        assert len(defs) == 2
        assert {d.name for d in defs} == {"get_weather", "calculator"}

    def test_register_overwrites_by_name(self):
        executor = ToolExecutor()
        executor.register(
            Tool(
                name="search",
                description="v1",
                parameters={"type": "object", "properties": {}},
                fn=lambda: "v1",
            )
        )
        executor.register(
            Tool(
                name="search",
                description="v2",
                parameters={"type": "object", "properties": {}},
                fn=lambda: "v2",
            )
        )
        assert len(executor) == 1
        assert executor.definitions[0].description == "v2"

    def test_contains_and_len(self):
        executor = ToolExecutor()
        t = Tool(
            name="ping",
            description="Ping",
            parameters={"type": "object", "properties": {}},
            fn=lambda: "pong",
        )
        executor.register(t)

        assert "ping" in executor
        assert "nonexistent" not in executor
        assert len(executor) == 1

    def test_non_string_result_is_converted(self):
        def return_int() -> int:
            return 42

        t = Tool(
            name="answer",
            description="Returns the answer",
            parameters={"type": "object", "properties": {}},
            fn=return_int,
        )
        executor = ToolExecutor()
        executor.register(t)

        result = executor.execute(
            ToolCall(id="c1", name="answer", arguments={})
        )

        assert result == "42"
        assert isinstance(result, str)
