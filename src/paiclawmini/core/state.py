"""
AgentState — Shared state for agent execution and multi-agent workflows.

Optimized for low memory footprint on Raspberry Pi.
"""

from __future__ import annotations

import time
import uuid
import copy
from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field


class AgentStatus(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    WAITING = "waiting"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Message(BaseModel):
    """A single message in the conversation."""

    role: str  # system | user | assistant | tool
    content: str
    name: Optional[str] = None
    tool_call_id: Optional[str] = None
    tool_calls: Optional[list[dict[str, Any]]] = None
    timestamp: float = Field(default_factory=time.time)


class TaskResult(BaseModel):
    """Result of an agent's task execution."""

    agent_id: str = ""
    status: AgentStatus = AgentStatus.COMPLETED
    output: str = ""
    error: Optional[str] = None
    tool_calls_made: int = 0
    tokens_used: int = 0
    duration_seconds: float = 0.0
    metadata: dict[str, Any] = Field(default_factory=dict)


class AgentState(BaseModel):
    """
    Shared state for agent execution.

    Holds conversation history, context variables, and task results.
    Kept lightweight for Pi's limited RAM.
    """

    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    messages: list[Message] = Field(default_factory=list)
    context: dict[str, Any] = Field(default_factory=dict)
    results: list[TaskResult] = Field(default_factory=list)
    current_agent: Optional[str] = None
    status: AgentStatus = AgentStatus.IDLE
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)

    def add_message(self, role: str, content: str, **kwargs) -> None:
        """Append a message to the conversation history."""
        self.messages.append(Message(role=role, content=content, **kwargs))
        self.updated_at = time.time()

    def add_result(self, result: TaskResult) -> None:
        """Add a task result."""
        self.results.append(result)
        self.updated_at = time.time()

    def set_context(self, key: str, value: Any) -> None:
        """Set a shared context variable."""
        self.context[key] = value
        self.updated_at = time.time()

    def get_context(self, key: str, default: Any = None) -> Any:
        """Get a shared context variable."""
        return self.context.get(key, default)

    def get_messages_for_llm(self) -> list[dict[str, Any]]:
        """Format messages for LLM API call."""
        formatted = []
        for msg in self.messages:
            entry: dict[str, Any] = {"role": msg.role, "content": msg.content}
            if msg.name:
                entry["name"] = msg.name
            if msg.tool_call_id:
                entry["tool_call_id"] = msg.tool_call_id
            if msg.tool_calls:
                entry["tool_calls"] = msg.tool_calls
            formatted.append(entry)
        return formatted

    def snapshot(self) -> "AgentState":
        """Create a deep copy for agent isolation."""
        return AgentState(
            id=self.id,
            messages=[m.model_copy() for m in self.messages],
            context=copy.deepcopy(self.context),
            results=[r.model_copy() for r in self.results],
            current_agent=self.current_agent,
            status=self.status,
            metadata=copy.deepcopy(self.metadata),
            created_at=self.created_at,
            updated_at=self.updated_at,
        )

    @property
    def last_message(self) -> Optional[Message]:
        return self.messages[-1] if self.messages else None

    @property
    def message_count(self) -> int:
        return len(self.messages)
