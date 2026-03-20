"""
Standard Library Tools — Lightweight built-in tools for PaiClawMini.

Tuned for Raspberry Pi:
    - Lower file size limits
    - Shorter timeouts for code execution
    - Smaller output buffers
    - GPIO tools for Pi-specific hardware interaction
"""

from __future__ import annotations

import os
import re
import json
import math
import datetime
from pathlib import Path
from typing import Optional

from paiclawmini.tools.base import Tool, tool


@tool(name="read_file", description="Read the contents of a file", category="filesystem", requires_filesystem=True)
def read_file(path: str, max_lines: int = 500) -> str:
    """Read file contents. Limited to 500 lines by default on Pi."""
    file_path = Path(path).expanduser().resolve()
    if not file_path.exists():
        return f"Error: File not found: {path}"
    if not file_path.is_file():
        return f"Error: Not a file: {path}"
    # Cap file size at 1MB on Pi
    if file_path.stat().st_size > 1_000_000:
        return f"Error: File too large ({file_path.stat().st_size} bytes). Max 1MB on Pi."
    try:
        lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
        if len(lines) > max_lines:
            return "\n".join(lines[:max_lines]) + f"\n\n... [{len(lines) - max_lines} more lines truncated]"
        return "\n".join(lines)
    except Exception as e:
        return f"Error reading file: {e}"


@tool(name="write_file", description="Write content to a file", category="filesystem", requires_filesystem=True)
def write_file(path: str, content: str) -> str:
    """Write content to a file. Creates directories if needed."""
    file_path = Path(path).expanduser().resolve()
    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")
        return f"Written {len(content)} bytes to {file_path}"
    except Exception as e:
        return f"Error writing file: {e}"


@tool(name="list_directory", description="List contents of a directory", category="filesystem", requires_filesystem=True)
def list_directory(path: str = ".", pattern: str = "*") -> str:
    """List directory contents. Limited to 100 entries on Pi."""
    dir_path = Path(path).expanduser().resolve()
    if not dir_path.is_dir():
        return f"Error: Not a directory: {path}"
    entries = sorted(dir_path.glob(pattern))[:100]
    lines = []
    for entry in entries:
        kind = "DIR" if entry.is_dir() else "FILE"
        size = ""
        if entry.is_file():
            s = entry.stat().st_size
            size = f" ({s:,} bytes)" if s < 1_000_000 else f" ({s / 1_000_000:.1f}MB)"
        lines.append(f"  [{kind}] {entry.name}{size}")
    header = f"Directory: {dir_path} ({len(entries)} entries)"
    return header + "\n" + "\n".join(lines) if lines else f"{header}\n  (empty)"


@tool(name="search_files", description="Search for files by name or content", category="filesystem", requires_filesystem=True)
def search_files(directory: str = ".", pattern: str = "**/*", text: Optional[str] = None) -> str:
    """Search files recursively. Limited to 30 results on Pi."""
    dir_path = Path(directory).expanduser().resolve()
    if not dir_path.is_dir():
        return f"Error: Not a directory: {directory}"
    matches = []
    for f in dir_path.glob(pattern):
        if not f.is_file():
            continue
        if text:
            try:
                content = f.read_text(encoding="utf-8", errors="replace")
                if text.lower() in content.lower():
                    matches.append(str(f))
            except Exception:
                continue
        else:
            matches.append(str(f))
        if len(matches) >= 30:
            break
    return f"Found {len(matches)} files:\n" + "\n".join(f"  {m}" for m in matches) if matches else "No files found."


@tool(name="run_python", description="Execute Python code in a sandbox", category="code")
def run_python(code: str) -> str:
    """Execute Python code in a restricted sandbox. 15s timeout on Pi."""
    from paiclawmini.security.sandbox import Sandbox
    sandbox = Sandbox(timeout_seconds=15, max_output_chars=10000)
    result = sandbox.execute(code)
    if result.success:
        output = result.output.strip()
        if result.return_value is not None:
            output += f"\nReturn value: {result.return_value}"
        if result.variables:
            safe_vars = {k: v for k, v in result.variables.items() if not k.startswith("_") and not callable(v)}
            if safe_vars:
                output += f"\nVariables: {safe_vars}"
        return output or "(no output)"
    return f"Error: {result.error}"


@tool(name="calculator", description="Evaluate a math expression safely", category="utility")
def calculator(expression: str) -> str:
    """Evaluate a math expression. Supports +, -, *, /, **, %, //, sqrt, pi, e."""
    allowed_names = {
        "abs": abs, "round": round, "min": min, "max": max,
        "sqrt": math.sqrt, "pi": math.pi, "e": math.e,
        "sin": math.sin, "cos": math.cos, "tan": math.tan,
        "log": math.log, "log10": math.log10, "ceil": math.ceil, "floor": math.floor,
    }
    try:
        clean = expression.strip()
        if any(c in clean for c in ";\n"):
            return "Error: Only single expressions allowed."
        result = eval(clean, {"__builtins__": {}}, allowed_names)  # noqa: S307
        return f"{expression} = {result}"
    except Exception as e:
        return f"Error: {e}"


@tool(name="text_summarize", description="Summarize text by extracting key sentences", category="text")
def text_summarize(text: str, max_sentences: int = 3) -> str:
    """Extractive summarization. Default 3 sentences on Pi (shorter)."""
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    if len(sentences) <= max_sentences:
        return text
    scored = []
    words = set(text.lower().split())
    for sent in sentences:
        score = len(set(sent.lower().split()) & words) / max(len(sent.split()), 1)
        if len(sent.split()) > 5:
            score *= 1.2
        scored.append((score, sent))
    scored.sort(reverse=True)
    top = [s for _, s in scored[:max_sentences]]
    ordered = [s for s in sentences if s in top]
    return " ".join(ordered)


@tool(name="json_parse", description="Parse JSON and optionally extract a key", category="text")
def json_parse(data: str, key: Optional[str] = None) -> str:
    """Parse JSON string. Use dot notation for nested keys (e.g. 'user.name')."""
    try:
        parsed = json.loads(data)
        if key:
            parts = key.split(".")
            result = parsed
            for part in parts:
                if isinstance(result, dict):
                    result = result[part]
                elif isinstance(result, list) and part.isdigit():
                    result = result[int(part)]
                else:
                    return f"Error: Cannot navigate '{part}' in {type(result).__name__}"
            return json.dumps(result, indent=2) if isinstance(result, (dict, list)) else str(result)
        return json.dumps(parsed, indent=2)
    except Exception as e:
        return f"Error: {e}"


@tool(name="current_datetime", description="Get the current date and time", category="utility")
def current_datetime() -> str:
    """Returns current date, time, and timezone."""
    now = datetime.datetime.now()
    return now.strftime("%Y-%m-%d %H:%M:%S (%A)")


@tool(name="system_info", description="Get Raspberry Pi system information", category="system")
def system_info() -> str:
    """Get CPU temp, memory usage, disk space, and uptime on Pi."""
    info = []

    # CPU temperature
    try:
        temp_path = Path("/sys/class/thermal/thermal_zone0/temp")
        if temp_path.exists():
            temp_c = int(temp_path.read_text().strip()) / 1000
            info.append(f"CPU Temperature: {temp_c:.1f}°C")
    except Exception:
        pass

    # Memory
    try:
        with open("/proc/meminfo") as f:
            meminfo = f.read()
        total = int(re.search(r"MemTotal:\s+(\d+)", meminfo).group(1)) // 1024
        available = int(re.search(r"MemAvailable:\s+(\d+)", meminfo).group(1)) // 1024
        used = total - available
        info.append(f"Memory: {used}MB / {total}MB ({used * 100 // total}% used)")
    except Exception:
        pass

    # Disk
    try:
        stat = os.statvfs("/")
        total_gb = (stat.f_blocks * stat.f_frsize) / (1024 ** 3)
        free_gb = (stat.f_bavail * stat.f_frsize) / (1024 ** 3)
        info.append(f"Disk: {total_gb - free_gb:.1f}GB / {total_gb:.1f}GB ({free_gb:.1f}GB free)")
    except Exception:
        pass

    # Uptime
    try:
        with open("/proc/uptime") as f:
            uptime_sec = float(f.read().split()[0])
        hours = int(uptime_sec // 3600)
        mins = int((uptime_sec % 3600) // 60)
        info.append(f"Uptime: {hours}h {mins}m")
    except Exception:
        pass

    # CPU model
    try:
        with open("/proc/cpuinfo") as f:
            cpuinfo = f.read()
        model = re.search(r"Model\s*:\s*(.+)", cpuinfo)
        if model:
            info.append(f"Hardware: {model.group(1).strip()}")
    except Exception:
        pass

    return "\n".join(info) if info else "System info unavailable (not running on Pi?)"


@tool(name="gpio_read", description="Read a GPIO pin state (Raspberry Pi only)", category="hardware")
def gpio_read(pin: int) -> str:
    """Read the state of a GPIO pin. Returns HIGH or LOW."""
    gpio_path = Path(f"/sys/class/gpio/gpio{pin}/value")
    if not gpio_path.exists():
        # Try to export the pin
        try:
            Path("/sys/class/gpio/export").write_text(str(pin))
            Path(f"/sys/class/gpio/gpio{pin}/direction").write_text("in")
        except Exception:
            return f"Error: GPIO pin {pin} not available. Run with sudo or check pin number."

    try:
        value = gpio_path.read_text().strip()
        return f"GPIO {pin}: {'HIGH' if value == '1' else 'LOW'}"
    except Exception as e:
        return f"Error reading GPIO {pin}: {e}"


@tool(name="gpio_write", description="Write to a GPIO pin (Raspberry Pi only)", category="hardware", is_dangerous=True)
def gpio_write(pin: int, value: int) -> str:
    """Set a GPIO pin to HIGH (1) or LOW (0)."""
    if value not in (0, 1):
        return "Error: Value must be 0 (LOW) or 1 (HIGH)"

    gpio_path = Path(f"/sys/class/gpio/gpio{pin}")
    if not gpio_path.exists():
        try:
            Path("/sys/class/gpio/export").write_text(str(pin))
        except Exception:
            return f"Error: Cannot export GPIO pin {pin}. Run with sudo."

    try:
        (gpio_path / "direction").write_text("out")
        (gpio_path / "value").write_text(str(value))
        return f"GPIO {pin} set to {'HIGH' if value == 1 else 'LOW'}"
    except Exception as e:
        return f"Error writing GPIO {pin}: {e}"


def get_all_stdlib_tools() -> list[Tool]:
    """Get all standard library tools."""
    return [
        read_file, write_file, list_directory, search_files,
        run_python, calculator, text_summarize, json_parse,
        current_datetime, system_info, gpio_read, gpio_write,
    ]


def get_safe_tools() -> list[Tool]:
    """Get tools that are safe to run without elevated permissions."""
    return [
        read_file, list_directory, search_files,
        run_python, calculator, text_summarize, json_parse,
        current_datetime, system_info,
    ]
