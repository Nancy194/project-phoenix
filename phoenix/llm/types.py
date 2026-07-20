"""Shared types for the LLM abstraction layer.

These types define the canonical interface between Phoenix and any LLM provider.
Every provider's native types are normalized into these.
"""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class Role(StrEnum):
    """Message role in a conversation."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class Message(BaseModel):
    """A single message in a chat conversation.

    Maps to the OpenAI chat message format, which has become the de facto
    industry standard (Anthropic, Together, Groq all support it).
    """

    role: Role
    content: str
    name: str | None = None
    tool_call_id: str | None = None
    tool_calls: list["ToolCall"] | None = None


class ToolCall(BaseModel):
    """A tool call requested by the LLM."""

    id: str
    name: str
    arguments: dict[str, Any]


class ToolDefinition(BaseModel):
    """Schema for a tool/function the LLM can invoke.

    parameters follows JSON Schema format.
    """

    name: str
    description: str
    parameters: dict[str, Any]


class Usage(BaseModel):
    """Token usage statistics."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class LLMResponse(BaseModel):
    """Normalized response from any LLM provider."""

    content: str
    model: str
    role: Role = Role.ASSISTANT
    finish_reason: str | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)
    usage: Usage | None = None


class LLMRequest(BaseModel):
    """Normalized request to any LLM provider."""

    messages: list[Message]
    model: str | None = None
    temperature: float = 0.7
    max_tokens: int = 4096
    tools: list[ToolDefinition] | None = None
    stop: list[str] | None = None


class StreamChunk(BaseModel):
    """A single chunk from a streaming LLM response.

    Unlike LLMResponse (which is a complete response), StreamChunk
    carries a delta — the new text since the previous chunk.
    """

    content: str = ""
    finish_reason: str | None = None
    model: str = ""
    usage: Usage | None = None
