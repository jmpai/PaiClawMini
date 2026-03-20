"""
PaiClawMini — Privacy-first autonomous agent framework for Raspberry Pi.

Lightweight, local-only AI agents optimized for ARM64 edge devices.
Connects to Ollama for local LLM inference on models from 0.5B to 7B parameters.
"""

__version__ = "0.1.0"

from paiclawmini.core.agent import Agent
from paiclawmini.core.orchestrator import Orchestrator
from paiclawmini.core.state import AgentState
from paiclawmini.llm.client import LLMClient
from paiclawmini.tools.base import Tool, tool
from paiclawmini.tools.registry import ToolRegistry
from paiclawmini.security.policy import SecurityPolicy
from paiclawmini.config import PaiClawMiniConfig

__all__ = [
    "Agent",
    "Orchestrator",
    "AgentState",
    "LLMClient",
    "Tool",
    "tool",
    "ToolRegistry",
    "SecurityPolicy",
    "PaiClawMiniConfig",
]
