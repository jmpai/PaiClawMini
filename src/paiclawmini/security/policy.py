"""
SecurityPolicy — Access control, PII redaction, and audit logging.

Same security model as PaiClaw, with Pi-specific path defaults.
"""

from __future__ import annotations

import re
import time
import logging
from typing import Any, Optional
from dataclasses import dataclass, field
from pathlib import Path

from paiclawmini.config import SecurityConfig

logger = logging.getLogger("paiclawmini.security")


@dataclass
class AuditEntry:
    """A logged security decision."""
    timestamp: float
    action: str
    tool_name: Optional[str] = None
    allowed: bool = True
    reason: str = ""
    details: dict[str, Any] = field(default_factory=dict)


# PII patterns
PII_PATTERNS = {
    "email": (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"), "[EMAIL_REDACTED]"),
    "phone": (re.compile(r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b"), "[PHONE_REDACTED]"),
    "ssn": (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[SSN_REDACTED]"),
    "card": (re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"), "[CARD_REDACTED]"),
}


class SecurityPolicy:
    """
    Controls what agents can and cannot do.

    Default Pi configuration:
        - Network: blocked (localhost always allowed)
        - Filesystem: /etc, /var, /root, /boot, /proc, /sys blocked
        - Code execution: sandboxed
        - PII: auto-redacted in logs
    """

    def __init__(self, config: Optional[SecurityConfig] = None):
        self.config = config or SecurityConfig()
        self._tool_allowlist: Optional[set[str]] = None
        self._tool_blocklist: Optional[set[str]] = None
        self._audit_log: list[AuditEntry] = []

    def allow_tool_call(self, tool_name: str, args: dict[str, Any]) -> bool:
        """Check if a tool call is permitted."""
        if self._tool_blocklist and tool_name in self._tool_blocklist:
            self._audit("tool_blocked", tool_name=tool_name, allowed=False, reason="blocklisted")
            return False

        if self._tool_allowlist and tool_name not in self._tool_allowlist:
            self._audit("tool_blocked", tool_name=tool_name, allowed=False, reason="not in allowlist")
            return False

        self._audit("tool_allowed", tool_name=tool_name, allowed=True)
        return True

    def allow_network_access(self, url: str) -> bool:
        """Check if a URL can be accessed."""
        # Always allow localhost for Ollama
        if any(h in url for h in ("localhost", "127.0.0.1", "0.0.0.0", "[::1]")):
            return True

        if not self.config.allow_network_access:
            self._audit("network_blocked", allowed=False, reason="network disabled")
            return False

        if self.config.allowed_domains:
            for domain in self.config.allowed_domains:
                if domain in url:
                    return True
            self._audit("network_blocked", allowed=False, reason="domain not allowed")
            return False

        return True

    def allow_file_access(self, path: str, write: bool = False) -> bool:
        """Check if a file path can be accessed."""
        resolved = str(Path(path).expanduser().resolve())

        for blocked in self.config.blocked_paths:
            if resolved.startswith(blocked):
                self._audit("file_blocked", allowed=False, reason=f"blocked path: {blocked}")
                return False

        self._audit("file_allowed", allowed=True)
        return True

    def allow_code_execution(self, code: str) -> bool:
        """Check if code execution is permitted."""
        if not self.config.allow_code_execution:
            return False

        dangerous = ["os.system", "subprocess", "shutil.rmtree", "__import__", "eval(", "exec("]
        for pattern in dangerous:
            if pattern in code:
                self._audit("code_blocked", allowed=False, reason=f"dangerous pattern: {pattern}")
                return False

        return True

    def redact_pii(self, text: str) -> str:
        """Redact PII from text."""
        if not self.config.redact_pii_in_logs:
            return text
        for name, (pattern, replacement) in PII_PATTERNS.items():
            text = pattern.sub(replacement, text)
        return text

    def set_tool_allowlist(self, tools: list[str]) -> None:
        self._tool_allowlist = set(tools)

    def set_tool_blocklist(self, tools: list[str]) -> None:
        self._tool_blocklist = set(tools)

    def get_audit_log(self) -> list[AuditEntry]:
        return list(self._audit_log)

    def clear_audit_log(self) -> None:
        self._audit_log.clear()

    def _audit(self, action: str, tool_name: Optional[str] = None, allowed: bool = True, reason: str = "", **kwargs) -> None:
        entry = AuditEntry(timestamp=time.time(), action=action, tool_name=tool_name, allowed=allowed, reason=reason, details=kwargs)
        self._audit_log.append(entry)
        if not allowed:
            logger.warning(f"[AUDIT] {action} | allowed={allowed} | {reason}")
