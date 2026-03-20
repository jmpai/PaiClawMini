"""
PaiClawMini CLI — Command-line interface for Raspberry Pi.

Usage:
    paiclawmini start        Start with dashboard (accessible over LAN)
    paiclawmini chat         Interactive terminal chat
    paiclawmini status       Check system and Ollama status
    paiclawmini doctor       Health check
    paiclawmini models       List available Ollama models
    paiclawmini pull MODEL   Pull a model via Ollama
    paiclawmini config show  Show current configuration
    paiclawmini config init  Create default config
"""

from __future__ import annotations

import sys
import asyncio
import logging

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import print as rprint

app = typer.Typer(
    name="paiclawmini",
    help="PaiClawMini — Privacy-first AI agents for Raspberry Pi",
    no_args_is_help=True,
)
console = Console()

BANNER = """[bold magenta]
 ____       _  ____ _               __  __ _       _
|  _ \\ __ _(_)/ ___| | __ ___      _|  \\/  (_)_ __ (_)
| |_) / _` | | |   | |/ _` \\ \\ /\\ / / |\\/| | | '_ \\| |
|  __/ (_| | | |___| | (_| |\\ V  V /| |  | | | | | | |
|_|   \\__,_|_|\\____|_|\\__,_| \\_/\\_/ |_|  |_|_|_| |_|_|
[/bold magenta]
[dim]Privacy-First AI for Raspberry Pi v0.1.0[/dim]
[dim]All data stays on your device. Powered by Ollama.[/dim]
"""


@app.command()
def start(
    host: str = typer.Option("0.0.0.0", help="Dashboard host (0.0.0.0 for LAN access)"),
    port: int = typer.Option(8421, help="Dashboard port"),
    no_dashboard: bool = typer.Option(False, help="Start without web dashboard"),
    config: str = typer.Option(None, help="Config file path"),
    verbose: bool = typer.Option(False, "-v", help="Verbose logging"),
):
    """Start PaiClawMini with the web dashboard."""
    rprint(BANNER)

    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO)

    from paiclawmini.config import PaiClawMiniConfig
    from paiclawmini.core.agent import Agent
    from paiclawmini.tools.stdlib import get_all_stdlib_tools

    cfg = PaiClawMiniConfig.load(config)

    default_agent = Agent(
        name="default",
        role="PaiClawMini Assistant",
        instructions=(
            "You are PaiClawMini, a privacy-first AI assistant running on a Raspberry Pi. "
            "All data stays on this device. Be concise — you're on limited hardware. "
            "You have tools for file operations, code execution, math, and Pi system info."
        ),
        tools=get_all_stdlib_tools(),
        verbose=verbose,
    )

    if no_dashboard:
        console.print("[green]PaiClawMini started (no dashboard).[/green]")
        console.print("Use 'paiclawmini chat' to interact.")
    else:
        from paiclawmini.dashboard.app import register_agent, set_config, run_dashboard
        register_agent(default_agent)
        set_config(cfg)

        import socket
        hostname = socket.gethostname()
        try:
            local_ip = socket.gethostbyname(hostname + ".local")
        except Exception:
            local_ip = "your-pi-ip"

        console.print(f"[green]Dashboard:[/green] http://{local_ip}:{port}")
        if cfg.dashboard.auth_token:
            console.print(f"[yellow]Auth token:[/yellow] {cfg.dashboard.auth_token}")
        console.print("[dim]Accessible from any device on your local network.[/dim]")
        console.print("[dim]Press Ctrl+C to stop.[/dim]\n")
        run_dashboard(host=host, port=port)


@app.command()
def chat(
    agent_name: str = typer.Option("default", help="Agent name"),
    config: str = typer.Option(None, help="Config file path"),
):
    """Interactive terminal chat."""
    rprint(BANNER)

    from paiclawmini.config import PaiClawMiniConfig
    from paiclawmini.core.agent import Agent
    from paiclawmini.tools.stdlib import get_all_stdlib_tools
    from paiclawmini.llm.client import LLMClient

    cfg = PaiClawMiniConfig.load(config)
    llm = LLMClient(cfg.llm)

    agent = Agent(
        name=agent_name,
        role="PaiClawMini Assistant",
        instructions="You are PaiClawMini on a Raspberry Pi. Be helpful and concise.",
        tools=get_all_stdlib_tools(),
        llm=llm,
    )

    console.print("[green]Chat started.[/green] Type 'exit' to quit.\n")

    async def _chat():
        while True:
            try:
                user_input = console.input("[bold cyan]You:[/bold cyan] ")
            except (EOFError, KeyboardInterrupt):
                break
            if user_input.strip().lower() in ("exit", "quit", "q"):
                break
            if not user_input.strip():
                continue

            with console.status("[dim]Thinking...[/dim]"):
                result = await agent.run(user_input)

            if result.output:
                console.print(f"\n[bold green]Pi:[/bold green] {result.output}\n")
            elif result.error:
                console.print(f"\n[bold red]Error:[/bold red] {result.error}\n")

            console.print(f"[dim]({result.duration_seconds:.1f}s, {result.tool_calls_made} tools)[/dim]\n")

    asyncio.run(_chat())
    console.print("\n[dim]Goodbye![/dim]")


@app.command()
def status(config: str = typer.Option(None, help="Config file path")):
    """Check PaiClawMini and Ollama status."""
    from paiclawmini.config import PaiClawMiniConfig
    from paiclawmini.llm.client import LLMClient

    cfg = PaiClawMiniConfig.load(config)

    async def _check():
        client = LLMClient(cfg.llm)
        healthy = await client.health_check()
        models = await client.models() if healthy else []
        await client.close()
        return healthy, models

    ok, models = asyncio.run(_check())

    table = Table(title="PaiClawMini Status")
    table.add_column("Component", style="cyan")
    table.add_column("Status")
    table.add_column("Details", style="dim")

    table.add_row("Ollama", "[green]Connected[/green]" if ok else "[red]Disconnected[/red]", cfg.llm.base_url)
    table.add_row("Model", "", cfg.llm.model)
    if models:
        names = [m.get("name", m.get("id", "?")) for m in models[:5]]
        table.add_row("Available Models", "", ", ".join(names))
    table.add_row("Network", "[red]Blocked[/red]" if not cfg.security.allow_network_access else "[yellow]Allowed[/yellow]", "")
    table.add_row("PII Redaction", "[green]On[/green]" if cfg.security.redact_pii_in_logs else "[dim]Off[/dim]", "")

    # Pi hardware
    try:
        from pathlib import Path
        temp = int(Path("/sys/class/thermal/thermal_zone0/temp").read_text().strip()) / 1000
        color = "red" if temp > 75 else "yellow" if temp > 60 else "green"
        table.add_row("CPU Temp", f"[{color}]{temp:.1f}°C[/{color}]", "")
    except Exception:
        pass

    console.print(table)


@app.command()
def doctor():
    """Run health checks."""
    rprint(BANNER)
    checks = []

    py = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    checks.append(("Python", sys.version_info >= (3, 10), py))

    for pkg in ["httpx", "pydantic", "typer", "rich", "starlette", "uvicorn", "yaml"]:
        try:
            __import__(pkg)
            checks.append((f"Package: {pkg}", True, "installed"))
        except ImportError:
            checks.append((f"Package: {pkg}", False, "missing"))

    # Optional
    try:
        __import__("cryptography")
        checks.append(("Encryption (optional)", True, "installed"))
    except ImportError:
        checks.append(("Encryption (optional)", None, "pip install paiclawmini[encryption]"))

    # Ollama
    from paiclawmini.llm.client import LLMClient
    ok = asyncio.run(LLMClient().health_check())
    checks.append(("Ollama", ok, "localhost:11434"))

    # Pi hardware
    from pathlib import Path
    checks.append(("GPIO sysfs", Path("/sys/class/gpio").exists(), "/sys/class/gpio"))
    checks.append(("CPU thermal", Path("/sys/class/thermal/thermal_zone0/temp").exists(), "thermal_zone0"))

    table = Table(title="PaiClawMini Health Check")
    table.add_column("Check", style="cyan")
    table.add_column("Status")
    table.add_column("Details", style="dim")

    for name, ok, detail in checks:
        if ok is True:
            icon = "[green]✓ PASS[/green]"
        elif ok is False:
            icon = "[red]✗ FAIL[/red]"
        else:
            icon = "[yellow]○ OPTIONAL[/yellow]"
        table.add_row(name, icon, detail)

    console.print(table)


@app.command()
def models(config: str = typer.Option(None, help="Config file path")):
    """List available Ollama models."""
    from paiclawmini.config import PaiClawMiniConfig
    from paiclawmini.llm.client import LLMClient

    cfg = PaiClawMiniConfig.load(config)

    async def _list():
        client = LLMClient(cfg.llm)
        result = await client.models()
        await client.close()
        return result

    model_list = asyncio.run(_list())

    if not model_list:
        console.print("[yellow]No models found. Is Ollama running?[/yellow]")
        console.print("Install Ollama: curl -fsSL https://ollama.com/install.sh | sh")
        console.print("Pull a model:   ollama pull tinyllama")
        return

    table = Table(title="Ollama Models")
    table.add_column("Model", style="cyan")
    table.add_column("Size", style="dim")

    for m in model_list:
        name = m.get("name", m.get("id", "unknown"))
        size = m.get("size", 0)
        size_str = f"{size / 1e9:.1f}GB" if size > 1e9 else f"{size / 1e6:.0f}MB" if size > 0 else ""
        table.add_row(name, size_str)

    console.print(table)


@app.command()
def pull(model_name: str = typer.Argument(..., help="Model to pull (e.g. tinyllama, phi3)")):
    """Pull a model via Ollama."""
    from paiclawmini.llm.client import LLMClient

    console.print(f"[dim]Pulling {model_name}... (this may take a while)[/dim]")

    async def _pull():
        client = LLMClient()
        ok = await client.pull_model(model_name)
        await client.close()
        return ok

    ok = asyncio.run(_pull())
    if ok:
        console.print(f"[green]✓ Model '{model_name}' pulled successfully.[/green]")
    else:
        console.print(f"[red]✗ Failed to pull '{model_name}'. Is Ollama running?[/red]")


# ─── Config subcommand ─────────────────────────────
config_app = typer.Typer(help="Manage configuration")
app.add_typer(config_app, name="config")


@config_app.command("show")
def config_show(path: str = typer.Option(None)):
    """Show current configuration."""
    from paiclawmini.config import PaiClawMiniConfig
    import yaml
    cfg = PaiClawMiniConfig.load(path)
    console.print(Panel(yaml.dump(cfg.model_dump(), default_flow_style=False, sort_keys=False), title="PaiClawMini Configuration"))


@config_app.command("init")
def config_init(path: str = typer.Option("~/.paiclawmini/config.yaml")):
    """Create default config file."""
    from paiclawmini.config import PaiClawMiniConfig
    cfg = PaiClawMiniConfig()
    saved = cfg.save(path)
    console.print(f"[green]Config created:[/green] {saved}")


if __name__ == "__main__":
    app()
