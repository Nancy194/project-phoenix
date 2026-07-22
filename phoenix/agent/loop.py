"""Agent loop — the think → act → observe cycle."""

from __future__ import annotations

from phoenix.agent.tool import ToolExecutor
from phoenix.llm.types import LLMRequest, LLMResponse, Message, Role


class Agent:
    """An agent that reasons, calls tools, and observes results in a loop.

    Usage:
        agent = Agent(llm, executor)
        answer = agent.run("What's the weather in Beijing?")
    """

    def __init__(
        self,
        llm: "LLM",  # noqa: F821
        executor: ToolExecutor,
        max_iterations: int = 5,
    ) -> None:
        self.llm = llm
        self.executor = executor
        self.max_iterations = max_iterations

    def run(self, question: str) -> LLMResponse:
        """Answer a question, calling tools as needed.

        The loop:
        1. Send messages + tools to LLM
        2. If LLM answers directly → return response
        3. If LLM requests tool calls → execute them, append results, loop
        4. If max_iterations reached → return last response
        """
        messages: list[Message] = [Message(role=Role.USER, content=question)]

        for _ in range(self.max_iterations):
            tools = self.executor.definitions or None
            request = LLMRequest(messages=messages, tools=tools)
            response = self.llm.chat(request)

            if not response.tool_calls:
                return response

            # Append assistant message with tool call requests
            messages.append(
                Message(
                    role=Role.ASSISTANT,
                    content=response.content,
                    tool_calls=response.tool_calls,
                )
            )

            # Execute each tool and append results
            for tc in response.tool_calls:
                try:
                    result = self.executor.execute(tc)
                except Exception as exc:
                    result = f"Error: {exc}"
                messages.append(
                    Message(role=Role.TOOL, content=result, tool_call_id=tc.id)
                )

        return response
