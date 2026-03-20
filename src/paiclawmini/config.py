"""
PaiClawMini Configuration — Tuned for Raspberry Pi and edge devices.

All defaults optimized for 4-8GB RAM ARM64 hardware running Ollama.
"""

from __future__ import annotations

import os
import yaml
from pathlib import Path
from typing import Optional
from pydantic import BaseModel, Field


class LLMConfig(BaseModel):
    """Configuration for the LLM provider (defaults to Ollama local)."""

    provider: str = "ollama"
    base_url: str = "http://localhost:11434/v1"
    api_key: str = "ollama"  # Ollama doesn't require a key
    model: str = "tinyllama"
    temperature: float = 0.7
    max_tokens: int = 1024  # Lower default for Pi memory constraints
    timeout: int = 180  # Longer timeout — Pi inference is slower
    stream: bool = True  # Streaming reduces memory pressure
    context_window: int = 2048  # Keep context small for RAM


class SecurityConfig(BaseModel):
    """Security and privacy — locked down by default."""

    allow_network_access: bool = False
    allow_code_execution: bool = True
    sandbox_code_execution: bool = True
    encrypt_memory: bool = False  # Off by default on Pi (saves CPU)
    allowed_domains: list[str] = Field(default_factory=list)
    blocked_paths: list[str] = Field(
        default_factory=lambda: ["/etc", "/var", "/root", "/boot", "/proc", "/sys"]
    )
    max_file_size_mb: int = 50
    redact_pii_in_logs: bool = True
    data_retention_days: int = 30


class MemoryConfig(BaseModel):
    """Memory system — lightweight, JSON-backed only."""

    persist_dir: str = "~/.paiclawmini/memory"
    short_term_max_items: int = 50  # Smaller window for limited RAM
    long_term_max_items: int = 5000


class RAGConfig(BaseModel):
    """Lightweight RAG — keyword search only, no vector DB."""

    enabled: bool = True
    chunk_size: int = 256  # Smaller chunks for limited context
    chunk_overlap: int = 30
    top_k: int = 3
    persist_dir: str = "~/.paiclawmini/rag"


class DashboardConfig(BaseModel):
    """Minimal web dashboard."""

    enabled: bool = True
    host: str = "0.0.0.0"  # Allow LAN access for headless Pi
    port: int = 8421
    auth_token: str = ""  # Optional token for LAN security


class ResourceConfig(BaseModel):
    """Resource constraints tuned for Raspberry Pi."""

    max_memory_mb: int = 1024  # Cap framework at 1GB
    max_concurrent_agents: int = 2  # Pi can't handle many
    max_tool_timeout_seconds: int = 30
    cpu_threads: int = 3  # Leave 1 core for OS on 4-core Pi
    batch_size: int = 4


class PaiClawMiniConfig(BaseModel):
    """Root configuration for PaiClawMini."""

    llm: LLMConfig = Field(default_factory=LLMConfig)
    security: SecurityConfig = Field(default_factory=SecurityConfig)
    memory: MemoryConfig = Field(default_factory=MemoryConfig)
    rag: RAGConfig = Field(default_factory=RAGConfig)
    dashboard: DashboardConfig = Field(default_factory=DashboardConfig)
    resources: ResourceConfig = Field(default_factory=ResourceConfig)
    workspace_dir: str = "~/.paiclawmini"
    log_level: str = "INFO"

    @classmethod
    def load(cls, path: Optional[str] = None) -> "PaiClawMiniConfig":
        """Load config from YAML, falling back to defaults."""
        if path is None:
            path = os.environ.get("PAICLAWMINI_CONFIG", "~/.paiclawmini/config.yaml")
        config_path = Path(path).expanduser()
        if config_path.exists():
            with open(config_path) as f:
                data = yaml.safe_load(f) or {}
            return cls(**data)
        return cls()

    def save(self, path: Optional[str] = None) -> Path:
        """Save config to YAML."""
        if path is None:
            path = f"{self.workspace_dir}/config.yaml"
        config_path = Path(path).expanduser()
        config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(config_path, "w") as f:
            yaml.dump(self.model_dump(), f, default_flow_style=False, sort_keys=False)
        return config_path
