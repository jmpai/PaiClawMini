"""
Orchestrator — Multi-agent coordination for PaiClawMini.

Supports sequential and parallel modes. Hierarchical mode available
but recommended only for Pi 5 with 8GB RAM.
"""

from __future__ import annotations

import asyncio
import logging
from enum import Enum
from typing import Any, Callable, Optional

from paiclawmini.core.agent import Agent
from paiclawmini.core.state import AgentState, AgentStatus, TaskResult

logger = logging.getLogger("paiclawmini.orchestrator")


class ExecutionMode(str, Enum):
    SEQUENTIAL = "sequential"
    PARALLEL = "parallel"
    HIERARCHICAL = "hierarchical"
    ROUTER = "router"


class Orchestrator:
    """
    Coordinates multiple agents to solve complex tasks.

    On Raspberry Pi, prefer SEQUENTIAL mode — PARALLEL can cause
    memory pressure when multiple agents call the LLM simultaneously.

    Example:
        orch = Orchestrator(
            agents=[researcher, writer],
            mode=ExecutionMode.SEQUENTIAL,
        )
        result = await orch.run("Summarize the system logs")
    """

    def __init__(
        self,
        agents: Optional[list[Agent]] = None,
        mode: ExecutionMode = ExecutionMode.SEQUENTIAL,
        supervisor: Optional[Agent] = None,
        router_fn: Optional[Callable[[str, list[Agent]], Agent]] = None,
        max_rounds: int = 5,  # Fewer rounds on Pi
        verbose: bool = False,
    ):
        self.agents = agents or []
        self.mode = mode
        self.supervisor = supervisor
        self.router_fn = router_fn
        self.max_rounds = max_rounds
        self.verbose = verbose
        self._agent_map = {a.name: a for a in self.agents}

    def add_agent(self, agent: Agent) -> None:
        self.agents.append(agent)
        self._agent_map[agent.name] = agent

    async def run(
        self,
        task: str,
        state: Optional[AgentState] = None,
        context: Optional[dict[str, Any]] = None,
    ) -> AgentState:
        """Execute the workflow."""
        state = state or AgentState()
        if context:
            for k, v in context.items():
                state.set_context(k, v)

        state.status = AgentStatus.RUNNING
        state.set_context("original_task", task)

        dispatch = {
            ExecutionMode.SEQUENTIAL: self._run_sequential,
            ExecutionMode.PARALLEL: self._run_parallel,
            ExecutionMode.HIERARCHICAL: self._run_hierarchical,
            ExecutionMode.ROUTER: self._run_router,
        }
        handler = dispatch.get(self.mode)
        if not handler:
            raise ValueError(f"Unknown mode: {self.mode}")
        return await handler(task, state)

    async def _run_sequential(self, task: str, state: AgentState) -> AgentState:
        current_task = task
        for agent in self.agents:
            if self.verbose:
                logger.info(f"[Sequential] Running: {agent.name}")

            result = await agent.run(current_task, state=state.snapshot())
            state.add_result(result)

            if result.status == AgentStatus.FAILED:
                state.status = AgentStatus.FAILED
                break

            if result.output:
                current_task = (
                    f"Previous agent ({agent.name}) produced:\n\n"
                    f"{result.output}\n\n"
                    f"Original task: {task}\n\nContinue."
                )
                state.set_context(f"{agent.name}_output", result.output)

        if state.status != AgentStatus.FAILED:
            state.status = AgentStatus.COMPLETED
        return state

    async def _run_parallel(self, task: str, state: AgentState) -> AgentState:
        if self.verbose:
            logger.info(f"[Parallel] Running {len(self.agents)} agents")

        coros = [agent.run(task, state=state.snapshot()) for agent in self.agents]
        results = await asyncio.gather(*coros, return_exceptions=True)

        for agent, result in zip(self.agents, results):
            if isinstance(result, Exception):
                state.add_result(TaskResult(agent_id=agent.id, status=AgentStatus.FAILED, error=str(result)))
            else:
                state.add_result(result)
                if result.output:
                    state.set_context(f"{agent.name}_output", result.output)

        state.status = AgentStatus.COMPLETED
        return state

    async def _run_hierarchical(self, task: str, state: AgentState) -> AgentState:
        if not self.supervisor:
            raise ValueError("Hierarchical mode requires a supervisor agent")

        worker_info = "\n".join(f"- {a.name}: {a.role}" for a in self.agents)
        supervisor_task = (
            f"You are a supervisor. TASK: {task}\n\n"
            f"WORKERS:\n{worker_info}\n\n"
            f"Decompose and delegate, then synthesize a final answer."
        )

        for _ in range(self.max_rounds):
            result = await self.supervisor.run(supervisor_task, state=state)
            state.add_result(result)
            if result.status == AgentStatus.COMPLETED:
                state.status = AgentStatus.COMPLETED
                break

        return state

    async def _run_router(self, task: str, state: AgentState) -> AgentState:
        selected = self.router_fn(task, self.agents) if self.router_fn else self.agents[0]
        if self.verbose:
            logger.info(f"[Router] Selected: {selected.name}")
        result = await selected.run(task, state=state)
        state.add_result(result)
        state.status = result.status
        return state
