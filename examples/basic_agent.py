"""
PaiClawMini Example — Basic Agent on Raspberry Pi

Demonstrates creating a simple agent that can answer questions,
check system info, and execute calculations.
"""

import asyncio
from paiclawmini import Agent, LLMClient
from paiclawmini.tools.stdlib import get_all_stdlib_tools


async def main():
    # Create agent with all stdlib tools
    agent = Agent(
        name="pi-assistant",
        role="Raspberry Pi Assistant",
        instructions=(
            "You are running on a Raspberry Pi. Be concise and efficient. "
            "You can check system info, read files, run Python code, and do math."
        ),
        tools=get_all_stdlib_tools(),
        llm=LLMClient(),  # Connects to Ollama at localhost:11434
    )

    # Run some tasks
    tasks = [
        "What's the current date and time?",
        "Calculate 2**32 - 1",
        "What's the system info?",
    ]

    for task in tasks:
        print(f"\n{'='*50}")
        print(f"Task: {task}")
        result = await agent.run(task)
        print(f"Output: {result.output}")
        print(f"({result.duration_seconds:.1f}s, {result.tool_calls_made} tool calls)")


if __name__ == "__main__":
    asyncio.run(main())
