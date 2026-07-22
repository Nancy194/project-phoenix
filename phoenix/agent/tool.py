"""Tool definition and execution for LLM function calling."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from phoenix.llm.types import ToolCall, ToolDefinition


class Tool:
    """A callable tool wrapping a Python function with JSON Schema parameters.

    A Tool is simultaneously:
    - A callable: ``tool(city="Beijing")`` executes the underlying function
    - A definition provider: ``tool.to_definition()`` produces the LLM-facing schema

    Created via the ``@tool`` decorator or directly::

        def get_weather(city: str) -> str:
            return f"{city}: 22°C"

        weather = Tool(
            name="get_weather",
            description="Get current weather for a city",
            parameters={
                "type": "object",
                "properties": {"city": {"type": "string", "description": "City name"}},
                "required": ["city"],
            },
            fn=get_weather,
        )
    """

    def __init__(
        self,
        name: str,
        description: str,
        parameters: dict[str, Any],
        fn: Callable[..., Any],
    ) -> None:
        self.name = name
        self.description = description
        self.parameters = parameters
        self._fn = fn

    def __call__(self, **kwargs: Any) -> Any:
        return self._fn(**kwargs)

    def to_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name=self.name,
            description=self.description,
            parameters=self.parameters,
        )


def tool(
    name: str,
    description: str,
    parameters: dict[str, Any],
) -> Callable[[Callable[..., Any]], Tool]:
    """Decorator that converts a function into a Tool.

    Usage:
        @tool(
            name="calculator",
            description="Perform arithmetic",
            parameters={
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "Math expression"}
                },
                "required": ["expression"],
            },
        )
        def calculator(expression: str) -> str:
            return str(eval(expression))
    """

    def decorator(fn: Callable[..., Any]) -> Tool:
        return Tool(name=name, description=description, parameters=parameters, fn=fn)

    return decorator


class ToolExecutor:
    """Manages a set of Tools and executes LLM-requested tool calls.

    Usage:
        executor = ToolExecutor()
        executor.register(weather_tool)
        executor.register(calculator_tool)

        # Pass tools to LLM
        request = LLMRequest(messages=..., tools=executor.definitions)

        # Execute what the LLM asked for
        for tc in response.tool_calls:
            result = executor.execute(tc)
    """

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        """Register a tool, keyed by name."""
        self._tools[tool.name] = tool

    def execute(self, tool_call: ToolCall) -> str:
        """Execute a tool call and return the result as a string.

        Raises:
            KeyError: if the requested tool is not registered.
        """
        tool = self._tools[tool_call.name]
        result = tool(**tool_call.arguments)
        return str(result)

    @property
    def definitions(self) -> list[ToolDefinition]:
        """Tool definitions ready for LLMRequest.tools."""
        return [t.to_definition() for t in self._tools.values()]

    def __contains__(self, name: str) -> bool:
        return name in self._tools

    def __len__(self) -> int:
        return len(self._tools)
