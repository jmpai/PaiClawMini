"""
Sandbox — Restricted Python execution for PaiClawMini.

Tuned for Pi: 15s default timeout (slower CPU), 10KB output cap.
"""

from __future__ import annotations

import ast
import sys
import io
import time
import signal
import logging
from typing import Any, Optional
from dataclasses import dataclass, field

logger = logging.getLogger("paiclawmini.security.sandbox")

# Modules safe to import in sandbox
SAFE_MODULES = {
    "math", "statistics", "random", "string", "re", "json", "csv",
    "datetime", "collections", "itertools", "functools", "operator",
    "textwrap", "unicodedata", "decimal", "fractions", "hashlib",
    "base64", "copy", "enum", "typing", "dataclasses", "abc",
}

# Modules explicitly blocked
BLOCKED_MODULES = {
    "os", "sys", "subprocess", "shutil", "socket", "http", "urllib",
    "requests", "ftplib", "smtplib", "telnetlib", "ctypes", "importlib",
    "code", "codeop", "compile", "signal", "multiprocessing", "threading",
    "RPi", "gpiozero", "spidev", "smbus",  # Pi hardware — use tools instead
}

BLOCKED_ATTRS = {"__subclasses__", "__bases__", "__globals__", "__code__"}


@dataclass
class SandboxResult:
    success: bool = False
    output: str = ""
    error: str = ""
    return_value: Any = None
    duration_seconds: float = 0.0
    variables: dict[str, Any] = field(default_factory=dict)


class Sandbox:
    """
    Sandboxed Python execution with AST validation.

    Default 15s timeout and 10KB output cap for Pi hardware.
    """

    def __init__(
        self,
        timeout_seconds: int = 15,
        max_output_chars: int = 10000,
        allowed_modules: Optional[set[str]] = None,
    ):
        self.timeout = timeout_seconds
        self.max_output = max_output_chars
        self.allowed_modules = allowed_modules or SAFE_MODULES

    def validate_code(self, code: str) -> tuple[bool, Optional[str]]:
        """Pre-execution AST validation."""
        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            return False, f"Syntax error: {e}"

        for node in ast.walk(tree):
            # Block dangerous imports
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                if isinstance(node, ast.Import):
                    names = [alias.name.split(".")[0] for alias in node.names]
                else:
                    names = [node.module.split(".")[0]] if node.module else []
                for name in names:
                    if name in BLOCKED_MODULES:
                        return False, f"Blocked import: {name}"
                    if name not in self.allowed_modules:
                        return False, f"Module not allowed: {name}"

            # Block dangerous function calls
            if isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Name) and func.id in ("eval", "exec", "__import__", "compile", "open", "input"):
                    return False, f"Blocked function: {func.id}"
                if isinstance(func, ast.Attribute) and func.attr in BLOCKED_ATTRS:
                    return False, f"Blocked attribute: {func.attr}"

        return True, None

    def execute(self, code: str, context: Optional[dict[str, Any]] = None) -> SandboxResult:
        """Execute code in a restricted environment."""
        # Validate first
        safe, error = self.validate_code(code)
        if not safe:
            return SandboxResult(success=False, error=f"Security validation failed: {error}")

        # Set up restricted builtins
        safe_builtins = {
            "abs": abs, "all": all, "any": any, "bin": bin, "bool": bool,
            "bytes": bytes, "chr": chr, "dict": dict, "dir": dir,
            "divmod": divmod, "enumerate": enumerate, "filter": filter,
            "float": float, "format": format, "frozenset": frozenset,
            "getattr": getattr, "hasattr": hasattr, "hash": hash, "hex": hex,
            "int": int, "isinstance": isinstance, "issubclass": issubclass,
            "iter": iter, "len": len, "list": list, "map": map, "max": max,
            "min": min, "next": next, "oct": oct, "ord": ord, "pow": pow,
            "print": print, "range": range, "repr": repr, "reversed": reversed,
            "round": round, "set": set, "slice": slice, "sorted": sorted,
            "str": str, "sum": sum, "tuple": tuple, "type": type, "zip": zip,
            "__import__": __import__,
            "True": True, "False": False, "None": None,
        }

        namespace = {"__builtins__": safe_builtins}
        if context:
            namespace.update(context)

        # Capture output
        old_stdout, old_stderr = sys.stdout, sys.stderr
        captured_out = io.StringIO()
        captured_err = io.StringIO()

        start = time.time()
        result = SandboxResult()

        def _timeout_handler(signum, frame):
            raise TimeoutError(f"Execution timed out after {self.timeout}s")

        try:
            # Set timeout (Unix only)
            if hasattr(signal, "SIGALRM"):
                signal.signal(signal.SIGALRM, _timeout_handler)
                signal.alarm(self.timeout)

            sys.stdout, sys.stderr = captured_out, captured_err
            exec(compile(code, "<sandbox>", "exec"), namespace)  # noqa: S102

            result.success = True
            result.output = captured_out.getvalue()[:self.max_output]
            result.variables = {
                k: v for k, v in namespace.items()
                if not k.startswith("_") and k != "builtins" and not callable(v)
            }

            # Extract return value
            if "result" in namespace:
                result.return_value = namespace["result"]

        except TimeoutError as e:
            result.error = str(e)
        except Exception as e:
            result.error = f"{type(e).__name__}: {e}"
            err_output = captured_err.getvalue()
            if err_output:
                result.error += f"\n{err_output[:self.max_output]}"
        finally:
            sys.stdout, sys.stderr = old_stdout, old_stderr
            if hasattr(signal, "SIGALRM"):
                signal.alarm(0)
            result.duration_seconds = time.time() - start

        return result
