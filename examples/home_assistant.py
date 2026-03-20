"""
PaiClawMini Example — Home Assistant Agent

A practical example: an always-on Pi assistant that can:
- Monitor system health (temperature, memory, disk)
- Read and index local documents
- Answer questions about your files
- Execute simple automations

Perfect for a headless Raspberry Pi on your home network.
"""

import asyncio
from paiclawmini import Agent, LLMClient, tool
from paiclawmini.tools.stdlib import get_safe_tools
from paiclawmini.rag.retriever import DocumentRetriever
from paiclawmini.memory.long_term import LongTermMemory


# Custom tools for home use
@tool(name="check_pi_health", description="Quick health check of the Pi", category="system")
def check_pi_health() -> str:
    """Check temperature, memory, and disk in one call."""
    from pathlib import Path
    import re, os

    report = []

    # Temperature
    try:
        temp = int(Path("/sys/class/thermal/thermal_zone0/temp").read_text().strip()) / 1000
        status = "OK" if temp < 65 else "WARM" if temp < 75 else "HOT!"
        report.append(f"Temperature: {temp:.1f}°C ({status})")
    except Exception:
        report.append("Temperature: unavailable")

    # Memory
    try:
        with open("/proc/meminfo") as f:
            m = f.read()
        total = int(re.search(r"MemTotal:\s+(\d+)", m).group(1)) // 1024
        avail = int(re.search(r"MemAvailable:\s+(\d+)", m).group(1)) // 1024
        report.append(f"Memory: {total - avail}MB used / {total}MB total ({avail}MB free)")
    except Exception:
        report.append("Memory: unavailable")

    # Disk
    try:
        s = os.statvfs("/")
        total = (s.f_blocks * s.f_frsize) / (1024**3)
        free = (s.f_bavail * s.f_frsize) / (1024**3)
        report.append(f"Disk: {total - free:.1f}GB used / {total:.1f}GB total ({free:.1f}GB free)")
    except Exception:
        report.append("Disk: unavailable")

    return "\n".join(report)


@tool(name="search_notes", description="Search indexed documents for relevant information", category="knowledge")
def search_notes(query: str) -> str:
    """Search through indexed documents."""
    retriever = DocumentRetriever()
    results = retriever.search(query, top_k=3)
    if not results:
        return "No relevant documents found."
    return retriever.format_context(results)


@tool(name="remember", description="Save an important fact to long-term memory", category="memory")
def remember(fact: str, importance: float = 0.7) -> str:
    """Save a fact to persistent memory."""
    ltm = LongTermMemory()
    record_id = ltm.add(fact, category="user_fact", importance=importance)
    return f"Remembered: '{fact}' (id: {record_id})"


@tool(name="recall", description="Search long-term memory for relevant facts", category="memory")
def recall(query: str) -> str:
    """Search persistent memory."""
    ltm = LongTermMemory()
    results = ltm.search(query, top_k=5)
    if not results:
        return "Nothing found in memory."
    return "\n".join(f"- {r.content}" for r in results)


async def main():
    # Combine stdlib tools with custom home tools
    tools = get_safe_tools() + [check_pi_health, search_notes, remember, recall]

    agent = Agent(
        name="home-pi",
        role="Home Assistant",
        instructions=(
            "You are a home assistant running on a Raspberry Pi. "
            "You help with system monitoring, answering questions from indexed documents, "
            "and remembering important facts. Be concise and practical."
        ),
        tools=tools,
        llm=LLMClient(),
    )

    # Index some documents if they exist
    retriever = DocumentRetriever()
    from pathlib import Path
    docs_dir = Path.home() / "Documents"
    if docs_dir.exists():
        count = retriever.index_directory(str(docs_dir))
        print(f"Indexed {count} chunks from ~/Documents")

    # Interactive loop
    print("\nHome Assistant ready. Type 'quit' to exit.\n")
    while True:
        try:
            query = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if query.lower() in ("quit", "exit", "q"):
            break
        if not query:
            continue

        result = await agent.run(query)
        print(f"\nPi: {result.output}")
        print(f"   ({result.duration_seconds:.1f}s, {result.tool_calls_made} tools)\n")


if __name__ == "__main__":
    asyncio.run(main())
