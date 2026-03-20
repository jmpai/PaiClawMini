"""
PaiClawMini Test Suite — Covers core, tools, security, memory, RAG, and config.
"""

import asyncio
import pytest
import tempfile
import os
from pathlib import Path

from paiclawmini.core.state import AgentState, AgentStatus, Message, TaskResult
from paiclawmini.tools.base import Tool, ToolParameter, tool
from paiclawmini.tools.registry import ToolRegistry
from paiclawmini.security.policy import SecurityPolicy
from paiclawmini.security.sandbox import Sandbox
from paiclawmini.memory.short_term import ShortTermMemory
from paiclawmini.memory.long_term import LongTermMemory
from paiclawmini.rag.retriever import DocumentRetriever
from paiclawmini.config import PaiClawMiniConfig


# ─── State ────────────────────────────────────────

class TestAgentState:
    def test_create(self):
        state = AgentState()
        assert state.status == AgentStatus.IDLE
        assert state.message_count == 0

    def test_add_message(self):
        state = AgentState()
        state.add_message("user", "Hello")
        state.add_message("assistant", "Hi there")
        assert state.message_count == 2
        assert state.last_message.content == "Hi there"

    def test_messages_for_llm(self):
        state = AgentState()
        state.add_message("system", "You are helpful")
        state.add_message("user", "Hello")
        msgs = state.get_messages_for_llm()
        assert len(msgs) == 2
        assert msgs[0]["role"] == "system"
        assert msgs[1]["content"] == "Hello"

    def test_context(self):
        state = AgentState()
        state.set_context("key", "value")
        assert state.get_context("key") == "value"
        assert state.get_context("missing", "default") == "default"

    def test_snapshot(self):
        state = AgentState()
        state.add_message("user", "test")
        state.set_context("k", "v")
        snap = state.snapshot()
        snap.add_message("assistant", "reply")
        assert state.message_count == 1
        assert snap.message_count == 2


# ─── Tools ────────────────────────────────────────

class TestTools:
    def test_create(self):
        t = Tool(name="test", description="A test tool")
        assert t.name == "test"

    def test_openai_schema(self):
        t = Tool(
            name="calc",
            description="Calculate",
            parameters=[ToolParameter(name="expr", type="string", description="Expression")],
        )
        schema = t.to_openai_schema()
        assert schema["type"] == "function"
        assert schema["function"]["name"] == "calc"
        assert "expr" in schema["function"]["parameters"]["properties"]

    def test_decorator(self):
        @tool(name="greet", description="Say hello")
        def greet(name: str) -> str:
            return f"Hello, {name}!"
        assert isinstance(greet, Tool)
        assert greet.name == "greet"
        assert len(greet.parameters) == 1

    def test_execution(self):
        @tool(name="add")
        def add(a: int, b: int) -> int:
            """Add two numbers."""
            return a + b
        result = asyncio.get_event_loop().run_until_complete(add.execute(a=3, b=4))
        assert result == 7


class TestToolRegistry:
    def test_register_and_get(self):
        reg = ToolRegistry()
        t = Tool(name="test", description="test")
        reg.register(t)
        assert reg.get("test") is t
        assert "test" in reg

    def test_list(self):
        reg = ToolRegistry()
        reg.register(Tool(name="a", description="a"))
        reg.register(Tool(name="b", description="b"))
        assert len(reg) == 2
        assert set(reg.list_names()) == {"a", "b"}

    def test_openai_format(self):
        reg = ToolRegistry()
        reg.register(Tool(name="t", description="t"))
        schemas = reg.get_openai_tools()
        assert len(schemas) == 1
        assert schemas[0]["function"]["name"] == "t"


# ─── Security ─────────────────────────────────────

class TestSecurityPolicy:
    def test_blocks_network(self):
        policy = SecurityPolicy()
        assert policy.allow_network_access("https://google.com") is False

    def test_allows_localhost(self):
        policy = SecurityPolicy()
        assert policy.allow_network_access("http://localhost:11434") is True

    def test_blocks_system_paths(self):
        policy = SecurityPolicy()
        assert policy.allow_file_access("/etc/passwd") is False
        assert policy.allow_file_access("/boot/config.txt") is False
        assert policy.allow_file_access("/proc/cpuinfo") is False

    def test_allows_home(self):
        policy = SecurityPolicy()
        assert policy.allow_file_access("~/documents/file.txt") is True

    def test_pii_redaction(self):
        policy = SecurityPolicy()
        text = "Email: test@example.com, Phone: 555-123-4567, SSN: 123-45-6789"
        redacted = policy.redact_pii(text)
        assert "[EMAIL_REDACTED]" in redacted
        assert "[PHONE_REDACTED]" in redacted
        assert "[SSN_REDACTED]" in redacted
        assert "test@example.com" not in redacted

    def test_tool_blocklist(self):
        policy = SecurityPolicy()
        policy.set_tool_blocklist(["dangerous_tool"])
        assert policy.allow_tool_call("safe_tool", {}) is True
        assert policy.allow_tool_call("dangerous_tool", {}) is False

    def test_audit_log(self):
        policy = SecurityPolicy()
        policy.allow_network_access("https://external.com")
        log = policy.get_audit_log()
        assert len(log) >= 1
        assert log[-1].allowed is False


class TestSandbox:
    def test_safe_code(self):
        sb = Sandbox()
        result = sb.execute("result = sum(range(10))\nprint(result)")
        assert result.success
        assert "45" in result.output

    def test_blocks_os(self):
        sb = Sandbox()
        result = sb.execute("import os")
        assert not result.success
        assert "Blocked import" in result.error

    def test_blocks_subprocess(self):
        sb = Sandbox()
        result = sb.execute("import subprocess")
        assert not result.success

    def test_blocks_eval(self):
        sb = Sandbox()
        result = sb.execute("eval('1+1')")
        assert not result.success

    def test_allows_math(self):
        sb = Sandbox()
        result = sb.execute("import math\nresult = math.pi\nprint(f'Pi={result:.4f}')")
        assert result.success
        assert "3.141" in result.output

    def test_validation(self):
        sb = Sandbox()
        safe, err = sb.validate_code("import subprocess\nsubprocess.run(['ls'])")
        assert not safe
        assert "Blocked import" in err

    def test_blocks_rpi_modules(self):
        sb = Sandbox()
        result = sb.execute("import RPi.GPIO as GPIO")
        assert not result.success
        assert "Blocked import" in result.error


# ─── Memory ───────────────────────────────────────

class TestShortTermMemory:
    def test_add_and_retrieve(self):
        m = ShortTermMemory(max_items=10)
        m.add("fact 1", importance=0.8)
        m.add("fact 2", importance=0.3)
        assert m.size == 2
        recent = m.get_recent(5)
        assert len(recent) == 2

    def test_max_capacity(self):
        m = ShortTermMemory(max_items=3)
        for i in range(5):
            m.add(f"item {i}")
        assert m.size == 3

    def test_search(self):
        m = ShortTermMemory()
        m.add("Python is a programming language")
        m.add("Raspberry Pi runs Linux")
        results = m.search("Raspberry")
        assert len(results) > 0
        assert "Raspberry" in results[0].content


class TestLongTermMemory:
    def test_add_and_search(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            m = LongTermMemory(persist_dir=tmpdir)
            m.add("Ollama runs local models", category="fact")
            m.add("PaiClawMini is for Raspberry Pi", category="fact")
            results = m.search("Raspberry")
            assert len(results) > 0

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            m1 = LongTermMemory(persist_dir=tmpdir)
            m1.add("persistent data", record_id="test123")
            m2 = LongTermMemory(persist_dir=tmpdir)
            assert m2.get("test123") is not None
            assert m2.get("test123").content == "persistent data"


# ─── RAG ──────────────────────────────────────────

class TestRAG:
    def test_index_and_search(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create test file
            test_file = Path(tmpdir) / "test.txt"
            test_file.write_text("Raspberry Pi is a small single-board computer. It runs Linux.")

            retriever = DocumentRetriever(persist_dir=tmpdir, chunk_size=100)
            count = retriever.index_file(str(test_file))
            assert count > 0

            results = retriever.search("Raspberry Pi computer")
            assert len(results) > 0
            assert "Raspberry" in results[0].content

    def test_index_text(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            retriever = DocumentRetriever(persist_dir=tmpdir)
            count = retriever.index_text("Ollama makes local LLMs easy to run")
            assert count > 0

    def test_format_context(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            retriever = DocumentRetriever(persist_dir=tmpdir)
            retriever.index_text("Test content for formatting")
            results = retriever.search("test content")
            context = retriever.format_context(results)
            assert "Retrieved Context" in context


# ─── Config ───────────────────────────────────────

class TestConfig:
    def test_defaults(self):
        cfg = PaiClawMiniConfig()
        assert cfg.llm.provider == "ollama"
        assert cfg.llm.base_url == "http://localhost:11434/v1"
        assert cfg.llm.model == "tinyllama"
        assert cfg.security.allow_network_access is False
        assert cfg.resources.cpu_threads == 3
        assert cfg.dashboard.host == "0.0.0.0"

    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = PaiClawMiniConfig()
            cfg.llm.model = "phi3"
            path = os.path.join(tmpdir, "config.yaml")
            cfg.save(path)
            loaded = PaiClawMiniConfig.load(path)
            assert loaded.llm.model == "phi3"
            assert loaded.llm.provider == "ollama"

    def test_pi_resource_defaults(self):
        cfg = PaiClawMiniConfig()
        assert cfg.resources.max_memory_mb == 1024
        assert cfg.resources.max_concurrent_agents == 2
        assert cfg.llm.max_tokens == 1024
        assert cfg.llm.timeout == 180
        assert cfg.llm.context_window == 2048
