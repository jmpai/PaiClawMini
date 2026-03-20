<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10+-blue?logo=python&logoColor=white" alt="Python 3.10+"/>
  <img src="https://img.shields.io/badge/License-Apache_2.0-green" alt="License"/>
  <img src="https://img.shields.io/badge/Platform-Raspberry_Pi-c51a4a?logo=raspberrypi&logoColor=white" alt="Raspberry Pi"/>
  <img src="https://img.shields.io/badge/LLM-Ollama_Local-blueviolet" alt="Ollama"/>
  <img src="https://img.shields.io/badge/Network-Blocked_by_Default-red" alt="Network Blocked"/>
  <img src="https://img.shields.io/badge/RAM-4--8GB-orange" alt="4-8GB RAM"/>
  <img src="https://img.shields.io/badge/Status-Alpha-orange" alt="Alpha"/>
</p>

<h1 align="center">🐾 PaiClawMini</h1>

<p align="center">
  <strong>Privacy-First AI Agents for Raspberry Pi</strong><br/>
  <em>Autonomous agents that run entirely on a $75 computer. No cloud. No telemetry. Ever.</em>
</p>

---

## What is PaiClawMini?

PaiClawMini is a stripped-down, Pi-optimized fork of [PaiClaw](https://github.com/jmpai/PaiClaw) — the privacy-first autonomous agent framework. It brings the same security-first architecture to **Raspberry Pi** and other ARM64 edge devices running Debian-based Linux.

Where PaiClaw targets a Mac Mini M1 with 16GB RAM and LMStudio, PaiClawMini targets a **Raspberry Pi 5 with 4–8GB RAM and Ollama**, running models from **0.5B to 7B parameters**.

### Why run AI on a Raspberry Pi?

A $75 Pi sitting in a closet can be your always-on, fully private AI assistant. It sees no cloud, sends no telemetry, and answers to no one but you. Use cases where this matters: home automation, medical offices, legal practices, offline environments, kids' devices, and anywhere sensitive data can't leave the building.

### What's different from PaiClaw?

| | PaiClaw | PaiClawMini |
|---|---|---|
| **Target** | Mac Mini M1 (16GB) | Raspberry Pi 5 (4-8GB) |
| **LLM Runtime** | LMStudio | Ollama |
| **Default Model** | Qwen 3.5 9B | TinyLlama 1.1B |
| **Vector DB** | ChromaDB | None (keyword search) |
| **Embeddings** | sentence-transformers | None |
| **RAG** | Semantic search | TF-IDF keyword scoring |
| **Memory cap** | 4GB framework | 1GB framework |
| **Dashboard** | localhost only | LAN-accessible (headless Pi) |
| **Context window** | 4096 tokens | 2048 tokens |
| **Encryption** | On by default | Off by default (CPU savings) |
| **Dependencies** | 11 packages | 8 packages (no ML libs) |
| **Extra tools** | — | GPIO read/write, system_info |
| **Systemd service** | No | Yes (starts on boot) |
| **Install** | pip | apt + pip + Ollama |

---

## Quick Start

### Prerequisites

- Raspberry Pi 4 or 5 (8GB recommended, 4GB minimum)
- Raspberry Pi OS 64-bit (Bookworm) or any Debian 11+ ARM64
- Python 3.10+

### One-Line Install

```bash
git clone https://github.com/jmpai/PaiClawMini.git
cd PaiClawMini
bash install.sh
```

The installer handles everything: checks your Pi, installs Ollama, pulls TinyLlama, configures swap, sets up a systemd service, and creates default config.

### Manual Install

```bash
# 1. Install Ollama
curl -fsSL https://ollama.com/install.sh | sh

# 2. Pull a model
ollama pull tinyllama

# 3. Install PaiClawMini
git clone https://github.com/jmpai/PaiClawMini.git
cd PaiClawMini
pip install -e .

# 4. Launch
paiclawmini start
```

### Run

```bash
# Start with web dashboard (accessible from any device on your LAN)
paiclawmini start

# Interactive terminal chat
paiclawmini chat

# Check status
paiclawmini status
```

Dashboard: `http://<your-pi-ip>:8421`

---

## Recommended Models for Raspberry Pi

| Model | Parameters | RAM Usage | Speed (Pi 5) | Best For |
|-------|-----------|-----------|---------------|----------|
| **TinyLlama** | 1.1B | ~3 GB | 5-7 tok/s | Default, fast responses |
| **Qwen2.5-0.5B** | 0.5B | ~1.5 GB | 10+ tok/s | Minimal RAM, quick tasks |
| **Qwen2.5-1.5B** | 1.5B | ~3 GB | 5-8 tok/s | Good quality, efficient |
| **Phi-3 Mini** | 3.8B | ~4 GB | 4-7 tok/s | Best quality under 4B |
| **Gemma2 2B** | 2B | ~3 GB | 5-7 tok/s | Strong reasoning |
| **Llama3.2 1B** | 1B | ~2.5 GB | 6-8 tok/s | Great all-rounder |
| **Mistral 7B** (Q4_K_M) | 7B | ~6 GB | 1-3 tok/s | Best quality, 8GB Pi only |

Pull any model with: `paiclawmini pull <model-name>` or `ollama pull <model-name>`

**Quantization**: Always use **Q4_K_M** for the best quality-to-RAM ratio. The "K" variants use higher precision for critical layers.

---

## Core Features

### Agents

```python
import asyncio
from paiclawmini import Agent, LLMClient
from paiclawmini.tools.stdlib import get_all_stdlib_tools

agent = Agent(
    name="pi-bot",
    role="Pi Assistant",
    tools=get_all_stdlib_tools(),
    llm=LLMClient(),  # Connects to Ollama at localhost:11434
)

result = asyncio.run(agent.run("What's the CPU temperature?"))
print(result.output)
```

Agents have shorter reasoning loops (10 iterations vs 20) and truncate long tool outputs to keep within Pi's limited context window.

### Built-in Tools

| Tool | Category | Description |
|------|----------|-------------|
| `read_file` | filesystem | Read files (500 line cap, 1MB max) |
| `write_file` | filesystem | Create or write files |
| `list_directory` | filesystem | List directory (100 entry cap) |
| `search_files` | filesystem | Recursive file search (30 result cap) |
| `run_python` | code | Sandboxed Python execution (15s timeout) |
| `calculator` | utility | Safe math expressions |
| `text_summarize` | text | Extractive summarization (3 sentences) |
| `json_parse` | text | Parse JSON with dot notation |
| `current_datetime` | utility | Current date and time |
| `system_info` | system | CPU temp, RAM, disk, uptime, hardware model |
| `gpio_read` | hardware | Read GPIO pin state (Pi only) |
| `gpio_write` | hardware | Set GPIO pin HIGH/LOW (Pi only) |

### Custom Tools

```python
from paiclawmini import tool

@tool(name="blink", description="Blink an LED", category="hardware")
def blink_led(pin: int, count: int = 3) -> str:
    # Your GPIO logic here
    return f"Blinked LED on pin {pin} {count} times"
```

### Multi-Agent Orchestration

```python
from paiclawmini import Agent, Orchestrator
from paiclawmini.core.orchestrator import ExecutionMode

# Prefer SEQUENTIAL on Pi — parallel causes memory pressure
pipeline = Orchestrator(
    agents=[analyzer, reporter],
    mode=ExecutionMode.SEQUENTIAL,
)
state = await pipeline.run("Check system health and write a report")
```

### Memory

Two tiers, both JSON-backed (no heavy dependencies):

- **Short-term**: Sliding window of 50 items (vs 100 on PaiClaw)
- **Long-term**: Persistent JSON storage with keyword search

```python
from paiclawmini.memory.long_term import LongTermMemory

memory = LongTermMemory()
memory.add("The living room sensor is on GPIO pin 17", importance=0.9)
results = memory.search("which pin is the living room sensor?")
```

### RAG (Keyword-Based)

Local document indexing with TF-IDF-inspired scoring. No vector DB, no embeddings library — runs entirely on keyword matching with stopword removal and IDF weighting.

```python
from paiclawmini.rag.retriever import DocumentRetriever

retriever = DocumentRetriever()  # 256-char chunks for small context windows
retriever.index_directory("~/documents")
results = retriever.search("wifi configuration", top_k=3)
```

---

## Security & Privacy

Same security model as PaiClaw, with Pi-specific defaults:

- **Network**: Blocked by default. Localhost always allowed for Ollama.
- **Filesystem**: `/etc`, `/var`, `/root`, `/boot`, `/proc`, `/sys` blocked
- **Code execution**: Sandboxed with 15s timeout, AST validation, blocked dangerous imports
- **GPIO hardware modules**: Blocked in sandbox (use the `gpio_read`/`gpio_write` tools instead)
- **PII redaction**: Auto-redacts emails, phones, SSNs, credit cards in logs
- **Encryption**: Optional (install with `pip install paiclawmini[encryption]`)
- **Dashboard auth**: Optional token for LAN access security

```python
from paiclawmini.security.policy import SecurityPolicy

policy = SecurityPolicy()
policy.allow_network_access("https://example.com")   # → False
policy.allow_file_access("/boot/config.txt")          # → False
policy.allow_file_access("~/projects/notes.txt")      # → True

# PII redaction
policy.redact_pii("Email: me@example.com")
# → "Email: [EMAIL_REDACTED]"
```

---

## Web Dashboard

Accessible at `http://<your-pi-ip>:8421` from any device on your local network. Designed for headless Pi setups where you control the Pi from your phone, laptop, or tablet.

**Pages**: Overview (system status, CPU temp, RAM, Ollama health), Chat, Agents, System Health, Config

**Optional auth**: Set `auth_token` in config to require `?token=yourtoken` on all requests.

**API endpoints**: `/api/status`, `/api/agents`, `/api/chat` (POST), `/api/config`, `/api/health`

---

## CLI Reference

```
paiclawmini start [OPTIONS]     Start with LAN-accessible dashboard
  --host TEXT                    Bind address [default: 0.0.0.0]
  --port INT                     Port [default: 8421]
  --no-dashboard                 CLI only, no web server
  -v, --verbose                  Debug logging

paiclawmini chat                Interactive terminal chat
paiclawmini status              System and Ollama status
paiclawmini doctor              Full health check (Python, deps, Ollama, GPIO, thermal)
paiclawmini models              List available Ollama models
paiclawmini pull MODEL          Pull a model via Ollama
paiclawmini config show         Display current config
paiclawmini config init         Create default config at ~/.paiclawmini/config.yaml
```

---

## Configuration

Config file: `~/.paiclawmini/config.yaml`

```yaml
llm:
  provider: ollama
  base_url: http://localhost:11434/v1
  api_key: ollama
  model: tinyllama
  temperature: 0.7
  max_tokens: 1024        # Lower for Pi memory
  timeout: 180            # Longer — Pi inference is slower
  stream: true
  context_window: 2048    # Keep small for RAM

security:
  allow_network_access: false
  allow_code_execution: true
  sandbox_code_execution: true
  encrypt_memory: false      # Off by default (saves CPU)
  blocked_paths: [/etc, /var, /root, /boot, /proc, /sys]
  redact_pii_in_logs: true

memory:
  persist_dir: ~/.paiclawmini/memory
  short_term_max_items: 50   # Smaller window
  long_term_max_items: 5000

rag:
  enabled: true
  chunk_size: 256            # Smaller chunks for limited context
  chunk_overlap: 30
  top_k: 3

dashboard:
  host: 0.0.0.0             # LAN accessible
  port: 8421
  auth_token: ""             # Set for basic LAN security

resources:
  max_memory_mb: 1024        # 1GB cap for framework
  max_concurrent_agents: 2
  max_tool_timeout_seconds: 30
  cpu_threads: 3             # Leave 1 core for OS
```

---

## Raspberry Pi Deployment Guide

### Hardware Recommendations

| Component | Minimum | Recommended |
|-----------|---------|-------------|
| **Board** | Pi 4 (4GB) | Pi 5 (8GB) |
| **Storage** | 32GB SD card | 64GB+ SSD via USB |
| **Cooling** | Heatsink | Active cooler (essential for sustained inference) |
| **Power** | Official PSU | Official PSU (5V/5A for Pi 5) |

### Resource Budget (Pi 5, 8GB)

| Component | RAM |
|-----------|-----|
| Raspberry Pi OS | ~1.5 GB |
| Ollama + TinyLlama 1.1B | ~3 GB |
| PaiClawMini | ~200 MB |
| **Available headroom** | **~3.3 GB** |

### Performance Tips

1. **Active cooling is not optional.** Without it, the CPU throttles at 80°C and inference drops 20-30%. The official Pi 5 Active Cooler costs $5 and eliminates this problem.

2. **Use an SSD instead of an SD card.** Model loading from SSD is 3-5x faster. A USB 3.0 SSD enclosure costs ~$10.

3. **Configure 4GB swap:**
   ```bash
   sudo bash scripts/setup_swap.sh
   ```

4. **Pin Ollama to 3 CPU cores** (leave 1 for OS):
   ```bash
   export OLLAMA_NUM_PARALLEL=1
   export GOMP_CPU_AFFINITY="0-2"
   ```

5. **Use the smallest model that works.** TinyLlama at 5-7 tok/s feels responsive. A 7B model at 1-3 tok/s feels sluggish.

6. **Run PaiClawMini as a systemd service** so it starts on boot:
   ```bash
   sudo systemctl enable paiclawmini
   sudo systemctl start paiclawmini
   ```

### Running as a Systemd Service

The installer can set this up automatically, or do it manually:

```bash
sudo tee /etc/systemd/system/paiclawmini.service << EOF
[Unit]
Description=PaiClawMini AI Agent
After=network.target ollama.service

[Service]
Type=simple
User=pi
ExecStart=/home/pi/.local/bin/paiclawmini start
Restart=on-failure

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now paiclawmini
```

---

## Project Structure

```
PaiClawMini/
├── src/paiclawmini/
│   ├── __init__.py              # Public API
│   ├── config.py                # Pi-tuned configuration
│   ├── cli.py                   # CLI with Ollama management
│   ├── core/
│   │   ├── agent.py             # Agent with shorter loops for Pi
│   │   ├── orchestrator.py      # Multi-agent coordination
│   │   └── state.py             # Shared state management
│   ├── llm/
│   │   └── client.py            # Ollama client (OpenAI-compat + native API)
│   ├── tools/
│   │   ├── base.py              # Tool model + @tool decorator
│   │   ├── registry.py          # Tool registry
│   │   └── stdlib.py            # 12 built-in tools (incl. GPIO, system_info)
│   ├── memory/
│   │   ├── short_term.py        # Sliding window (50 items)
│   │   └── long_term.py         # Persistent JSON storage
│   ├── rag/
│   │   └── retriever.py         # Keyword-based retrieval (no vector DB)
│   ├── security/
│   │   ├── policy.py            # Access control + audit logging
│   │   ├── sandbox.py           # Sandboxed Python (15s timeout)
│   │   └── encryption.py        # Optional Fernet encryption
│   └── dashboard/
│       └── app.py               # Lightweight web UI with Pi health monitoring
├── examples/
│   ├── basic_agent.py           # Simple agent
│   ├── multi_agent_pi.py        # Sequential pipeline
│   ├── gpio_agent.py            # GPIO hardware control
│   └── home_assistant.py        # Always-on home assistant
├── scripts/
│   └── setup_swap.sh            # Configure 4GB swap
├── tests/
│   └── test_core.py             # 38 tests
├── install.sh                   # One-line Pi installer
├── pyproject.toml               # Minimal dependencies (8 packages)
├── LICENSE                      # Apache 2.0
└── README.md
```

---

## Dependencies

Only 8 core packages — no ML libraries, no vector databases:

| Package | Purpose | Size |
|---------|---------|------|
| httpx | Async HTTP for Ollama API | ~1 MB |
| pydantic | Config validation | ~3 MB |
| pyyaml | YAML config | ~200 KB |
| rich | Terminal UI | ~3 MB |
| typer | CLI framework | ~200 KB |
| uvicorn | ASGI server | ~300 KB |
| starlette | Web dashboard | ~400 KB |
| jinja2 | Templates | ~500 KB |

**Total install footprint: ~15 MB** (vs ~500MB+ for PaiClaw with ChromaDB + sentence-transformers)

Optional: `pip install paiclawmini[encryption]` adds `cryptography` (~2 MB)

---

## Roadmap

- [ ] I2C/SPI sensor integration tools
- [ ] Camera module integration (Pi Camera)
- [ ] Home Assistant MQTT bridge
- [ ] Cluster mode (multiple Pis as a distributed agent swarm)
- [ ] Voice interface via USB microphone
- [ ] Scheduled tasks (cron-based agent triggers)
- [ ] Model auto-selection based on available RAM
- [ ] Bluetooth device management tools

---

## Contributing

1. Fork and create a feature branch
2. `pip install -e ".[dev]"` to install dev dependencies
3. `pytest tests/ -v` to run tests
4. Submit a PR — all contributions must keep PaiClawMini lightweight

---

## License

Apache 2.0 — see [LICENSE](LICENSE) for details.

---

<p align="center">
  <em>A $75 computer. A 1B parameter model. Your data never leaves the room.</em><br/>
  <strong>That's PaiClawMini.</strong>
</p>
