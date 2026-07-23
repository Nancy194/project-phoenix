"""Agent Test Harness — verify Agent tool selection and parameter accuracy."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from phoenix.agent.loop import Agent
from phoenix.agent.tool import Tool, ToolExecutor


class RecordingExecutor:
    """Wraps a ToolExecutor, recording every executed tool call."""

    def __init__(self, real: ToolExecutor) -> None:
        self._real = real
        self.calls: list[dict] = []  # [{name, args, result}, ...]

    def execute(self, tool_call: "ToolCall") -> str:  # noqa: F821
        try:
            result = self._real.execute(tool_call)
        except Exception as exc:
            self.calls.append({
                "name": tool_call.name,
                "args": tool_call.arguments,
                "result": f"Error: {exc}",
            })
            raise
        self.calls.append({
            "name": tool_call.name,
            "args": tool_call.arguments,
            "result": result,
        })
        return result

    @property
    def definitions(self) -> list:
        return self._real.definitions

    def tool_names(self) -> list[str]:
        return [c["name"] for c in self.calls]


class AgentTestCase(BaseModel):
    """A test case for Agent behavior verification."""

    name: str
    question: str
    tools: list  # list[Tool] — Pydantic handles arbitrary objects via arbitrary_types
    expected_tool_sequence: list[str] = []     # ordered list of expected tool names
    forbidden_tools: list[str] = []            # tools that must NOT be called
    expected_args_contain: dict[str, str] = {} # tool_name → expected substring in args
    max_iterations: int = 3

    model_config = ConfigDict(arbitrary_types_allowed=True)


class AgentTestResult(BaseModel):
    """Result of an Agent behavior test."""

    case_name: str
    answer: str
    tool_sequence: list[str]
    iterations: int
    passed: bool
    failures: list[str] = []
    details: list[str] = []  # human-readable check results


class AgentTestHarness:
    """Runs Agent test cases and reports behavioral results.

    Usage:
        harness = AgentTestHarness()
        result = harness.run(case, llm)
        assert result.passed, result.failures
    """

    def run(self, case: AgentTestCase, llm: "LLM") -> AgentTestResult:  # noqa: F821
        executor = ToolExecutor()
        for tool in case.tools:
            executor.register(tool)
        recorder = RecordingExecutor(executor)

        agent = Agent(llm, recorder, max_iterations=case.max_iterations)
        response = agent.run(case.question)

        failures: list[str] = []
        details: list[str] = []

        # Check 1: tool sequence
        actual_names = recorder.tool_names()
        if actual_names != case.expected_tool_sequence:
            failures.append(
                f"tool_sequence: expected {case.expected_tool_sequence}, got {actual_names}"
            )
            details.append(f"FAIL tool_sequence: {actual_names}")
        else:
            details.append(f"PASS tool_sequence: {actual_names}")

        # Check 2: forbidden tools
        for forbidden in case.forbidden_tools:
            if forbidden in actual_names:
                failures.append(f"forbidden_tool: {forbidden} was called")
                details.append(f"FAIL forbidden_tool: {forbidden} called")
            else:
                details.append(f"PASS forbidden_tool: {forbidden} not called")

        # Check 3: expected args
        for tool_name, expected_substr in case.expected_args_contain.items():
            found = False
            for call in recorder.calls:
                if call["name"] == tool_name:
                    args_str = str(call["args"])
                    if expected_substr in args_str:
                        found = True
                        break
            if found:
                details.append(f"PASS arg_check: {tool_name} args contain '{expected_substr}'")
            else:
                failures.append(
                    f"arg_check: {tool_name} args missing '{expected_substr}'"
                )
                actual_args = [
                    c["args"] for c in recorder.calls if c["name"] == tool_name
                ]
                details.append(
                    f"FAIL arg_check: {tool_name} expected '{expected_substr}' in {actual_args}"
                )

        # Check 4: iteration count (never exceeded)
        details.append(f"INFO iterations: {len(actual_names)}")

        return AgentTestResult(
            case_name=case.name,
            answer=response.content,
            tool_sequence=actual_names,
            iterations=len(actual_names),
            passed=len(failures) == 0,
            failures=failures,
            details=details,
        )
