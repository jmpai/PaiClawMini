"""
PaiClawMini Example — Multi-Agent Pipeline on Raspberry Pi

Demonstrates sequential orchestration with two agents.
Keep agent count low on Pi to avoid memory pressure.
"""

import asyncio
from paiclawmini import Agent, Orchestrator, LLMClient
from paiclawmini.core.orchestrator import ExecutionMode
from paiclawmini.tools.stdlib import get_safe_tools


async def main():
    llm = LLMClient()

    analyzer = Agent(
        name="analyzer",
        role="System Analyzer",
        instructions="Analyze the Raspberry Pi system and report key metrics.",
        tools=get_safe_tools(),
        llm=llm,
    )

    reporter = Agent(
        name="reporter",
        role="Report Writer",
        instructions="Take analysis results and write a concise summary report.",
        tools=[],  # No tools — just summarizes
        llm=llm,
    )

    pipeline = Orchestrator(
        agents=[analyzer, reporter],
        mode=ExecutionMode.SEQUENTIAL,
        verbose=True,
    )

    state = await pipeline.run("Check the system health and write a status report")

    # Get final output from last agent
    if state.results:
        print("\n=== Final Report ===")
        print(state.results[-1].output)


if __name__ == "__main__":
    asyncio.run(main())
