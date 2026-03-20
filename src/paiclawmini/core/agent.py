"""
Agent — Autonomous agent engine for PaiClawMini.

Optimized for Raspberry Pi: shorter reasoning loops, smaller context windows,
conservative tool-call limits, and streaming-first for lower memory pressure.
"""

from __future__ import annotations

import json
import time
import uuid
import logging
from typing import Any, Callable, Optional

from paiclawmini.core.state import AgentState, AgentStatus, TaskResult, Message
from paiclawmini.tools.base import Tool
from paiclawmini.tools.registry import ToolRegistry

logger = logging.getLogger("paiclawmini.agent")


class Agent:
    """
    An autonomous agent that reasons, uses tools, and completes tasks.

    Tuned for Pi constraints:
        - max_iterations defaults to 10 (vs 20 on full PaiClaw)
        - max_tool_calls defaults to 20 (vs 50)
        - Streaming enabled by default for lower peak RAM

    Example:
        agent = Agent(
            name="assistant",
            tools=get_all_stdlib_tools(),
            llm=LLMClient(),
        )
        result = await agent.run("List the files in /home/pi/projects")
    """

    def __init__(
        self,
        name: str,
        role: str = "Assistant",
        instructions: str = "You are a helpful AI assistant running locally on a Raspberry Pi.",
        tools: Optional[list[Tool]] = None,
        llm: Optional["LLMClient"] = None,
        security_policy: Optional["SecurityPolicy"] = None,
        max_iterations: int = 10,
        max_tool_calls: int = 20,
        verbose: bool = False,
    ):
        self.id = str(uuid.uuid4())[:12]
        self.name = name
        self.role = role
        self.instructions = instructions
        self.max_iterations = max_iterations
        self.max_tool_calls = max_tool_calls
        self.verbose = verbose

        self.tool_registry = ToolRegistry()
        if tools:
            for t in tools:
                self.tool_registry.register(t)

        self._llm = llm
        self._security_policy = security_policy

        # Lifecycle hooks
        self._on_start: Optional[Callable] = None
        self._on_complete: Optional[Callable] = None
        self._on_error: Optional[Callable] = None
        self._on_tool_call: Optional[Callable] = None

    @property
    def llm(self):
        if self._llm is None:
            from paiclawmini.llm.client import LLMClient
            self._llm = LLMClient()
        return self._llm

    @property
    def security_policy(self):
        if self._security_policy is None:
            from paiclawmini.security.policy import SecurityPolicy
            self._security_policy = SecurityPolicy()
        return self._security_policy

    def on_start(self, fn: Callable) -> Callable:
        self._on_start = fn
        return fn

    def on_complete(self, fn: Callable) -> Callable:
        self._on_complete = fn
        return fn

    def on_error(self, fn: Callable) -> Callable:
        self._on_error = fn
        return fn

    def on_tool_call(self, fn: Callable) -> Callable:
        self._on_tool_call = fn
        return fn

    async def run(
        self,
        task: str,
        state: Optional[AgentState] = None,
        context: Optional[dict[str, Any]] = None,
    ) -> TaskResult:
        """Execute a task autonomously."""
        start_time = time.time()
        state = state or AgentState()
        state.current_agent = self.name
        state.status = AgentStatus.RUNNING

        if context:
            for k, v in context.items():
                state.set_context(k, v)

        if self._on_start:
            self._on_start(self, task)

        # System prompt
        system_prompt = (
            f"You are {self.name}, a {self.role}.\n\n"
            f"{self.instructions}\n\n"
            f"You have access to the following tools:\n"
            f"{self._format_tool_list()}\n\n"
            f"IMPORTANT: You are running on a resource-constrained device. "
            f"Be concise and efficient. Avoid unnecessary tool calls. "
            f"When a task is complete, respond with your final answer directly."
        )
        state.add_message("system", system_prompt)
        state.add_message("user", task)

        tool_calls_made = 0
        tokens_used = 0
        final_output = ""
        error = None

        try:
            for iteration in range(self.max_iterations):
                if self.verbose:
                    logger.info(f"[{self.name}] Iteration {iteration + 1}")

                # Get tools in OpenAI format
                tools_schema = self.tool_registry.get_openai_tools() if len(self.tool_registry) > 0 else None

                # Call LLM
                response = await self.llm.chat(
                    messages=state.get_messages_for_llm(),
                    tools=tools_schema,
                    stream=False,
                )

                # Extract response
                choice = response.get("choices", [{}])[0]
                message = choice.get("message", {})
                finish_reason = choice.get("finish_reason", "stop")
                content = message.get("content", "")
                tool_calls = message.get("tool_calls")

                # Track tokens
                usage = response.get("usage", {})
                tokens_used += usage.get("total_tokens", 0)

                # Add assistant message to state
                msg_kwargs = {}
                if tool_calls:
                    msg_kwargs["tool_calls"] = tool_calls
                state.add_message("assistant", content or "", **msg_kwargs)

                # If no tool calls, we're done
                if not tool_calls or finish_reason == "stop":
                    final_output = content or ""
                    break

                # Execute tool calls
                for tc in tool_calls:
                    if tool_calls_made >= self.max_tool_calls:
                        state.add_message("system", "Tool call limit reached. Provide your final answer now.")
                        break

                    func = tc.get("function", {})
                    tool_name = func.get("name", "")
                    tool_args_str = func.get("arguments", "{}")
                    tool_call_id = tc.get("id", f"call_{tool_calls_made}")

                    try:
                        tool_args = json.loads(tool_args_str) if isinstance(tool_args_str, str) else tool_args_str
                    except json.JSONDecodeError:
                        tool_args = {}

                    # Security check
                    if not self.security_policy.allow_tool_call(tool_name, tool_args):
                        state.add_message(
                            "tool",
                            f"Error: Tool '{tool_name}' blocked by security policy.",
                            tool_call_id=tool_call_id,
                        )
                        tool_calls_made += 1
                        continue

                    # Execute
                    if self._on_tool_call:
                        self._on_tool_call(self, tool_name, tool_args)

                    try:
                        if self.verbose:
                            logger.info(f"[{self.name}] Tool: {tool_name}({tool_args})")

                        result = await self.tool_registry.execute(tool_name, tool_args)
                        result_str = str(result) if result is not None else "Done."

                        # Truncate long results for Pi's limited context
                        if len(result_str) > 2000:
                            result_str = result_str[:2000] + "\n... [truncated for memory]"

                        state.add_message("tool", result_str, tool_call_id=tool_call_id)
                    except Exception as e:
                        state.add_message("tool", f"Error: {str(e)}", tool_call_id=tool_call_id)

                    tool_calls_made += 1

            state.status = AgentStatus.COMPLETED

        except Exception as e:
            error = str(e)
            state.status = AgentStatus.FAILED
            logger.error(f"[{self.name}] Error: {e}")
            if self._on_error:
                self._on_error(self, e)

        duration = time.time() - start_time
        result = TaskResult(
            agent_id=self.id,
            status=state.status,
            output=final_output,
            error=error,
            tool_calls_made=tool_calls_made,
            tokens_used=tokens_used,
            duration_seconds=duration,
        )

        if self._on_complete:
            self._on_complete(self, result)

        return result

    def _format_tool_list(self) -> str:
        """Format available tools for the system prompt."""
        if len(self.tool_registry) == 0:
            return "No tools available."
        lines = []
        for tool in self.tool_registry.list_tools():
            params = ", ".join(f"{p.name}: {p.type}" for p in tool.parameters)
            lines.append(f"- {tool.name}({params}): {tool.description}")
        return "\n".join(lines)
