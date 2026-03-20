"""
Dashboard — Minimal Starlette web dashboard for PaiClawMini.

Designed for low memory and CPU usage on Raspberry Pi.
Accessible over LAN for headless Pi setups.
Optional auth token for basic security on local networks.
"""

from __future__ import annotations

import asyncio
import json
import time
import logging
from typing import Any, Optional

from starlette.applications import Starlette
from starlette.routing import Route
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse
import uvicorn

logger = logging.getLogger("paiclawmini.dashboard")

# ─── Global State ─────────────────────────────────
_agents: dict[str, Any] = {}
_conversations: list[dict] = []
_config = None
_start_time = time.time()
_auth_token: str = ""


def register_agent(agent) -> None:
    _agents[agent.name] = agent


def set_config(config) -> None:
    global _config, _auth_token
    _config = config
    _auth_token = config.dashboard.auth_token if config else ""


def _check_auth(request: Request) -> bool:
    """Check auth token if configured."""
    if not _auth_token:
        return True
    token = request.query_params.get("token", "") or request.headers.get("Authorization", "").replace("Bearer ", "")
    return token == _auth_token


# ─── HTML ─────────────────────────────────────────

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PaiClawMini Dashboard</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:-apple-system,BlinkMacSystemFont,sans-serif;background:#0d1117;color:#c9d1d9;min-height:100vh}
.header{background:#161b22;border-bottom:1px solid #30363d;padding:12px 20px;display:flex;align-items:center;gap:12px}
.header h1{font-size:18px;color:#58a6ff}
.header .badge{background:#238636;color:#fff;font-size:11px;padding:2px 8px;border-radius:10px}
.header .pi-badge{background:#c2185b;color:#fff;font-size:11px;padding:2px 8px;border-radius:10px}
nav{background:#161b22;border-bottom:1px solid #30363d;padding:0 20px;display:flex;gap:0}
nav a{color:#8b949e;text-decoration:none;padding:10px 16px;font-size:14px;border-bottom:2px solid transparent}
nav a:hover{color:#c9d1d9}
nav a.active{color:#58a6ff;border-bottom-color:#58a6ff}
.main{padding:20px;max-width:1000px;margin:0 auto}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:12px;margin-bottom:20px}
.card{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:16px}
.card h3{font-size:13px;color:#8b949e;margin-bottom:4px}
.card .value{font-size:24px;font-weight:600;color:#58a6ff}
.card .value.green{color:#3fb950}
.card .value.red{color:#f85149}
.card .value.yellow{color:#d29922}
.section{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:16px;margin-bottom:16px}
.section h2{font-size:16px;margin-bottom:12px;color:#58a6ff}
.chat-box{display:flex;gap:8px;margin-bottom:12px}
.chat-box input{flex:1;background:#0d1117;border:1px solid #30363d;color:#c9d1d9;padding:8px 12px;border-radius:6px;font-size:14px}
.chat-box button{background:#238636;color:#fff;border:none;padding:8px 16px;border-radius:6px;cursor:pointer;font-size:14px}
.chat-box button:hover{background:#2ea043}
.messages{max-height:300px;overflow-y:auto;font-size:13px}
.msg{padding:8px;border-bottom:1px solid #21262d}
.msg.user{color:#d2a8ff}
.msg.assistant{color:#7ee787}
.msg .meta{font-size:11px;color:#484f58;margin-top:4px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:6px 10px;border-bottom:1px solid #21262d}
th{color:#8b949e;font-weight:600}
.tag{display:inline-block;padding:1px 6px;border-radius:4px;font-size:11px}
.tag.pass{background:#238636;color:#fff}
.tag.fail{background:#da3633;color:#fff}
pre{background:#0d1117;padding:12px;border-radius:6px;overflow-x:auto;font-size:12px;color:#8b949e}
.temp-warn{color:#d29922;font-weight:600}
.temp-crit{color:#f85149;font-weight:600}
</style>
</head>
<body>
<div class="header">
  <h1>PaiClawMini</h1>
  <span class="pi-badge">Raspberry Pi</span>
  <span class="badge" id="status-badge">Loading...</span>
</div>
<nav>
  <a href="#" class="active" onclick="showPage('overview')">Overview</a>
  <a href="#" onclick="showPage('chat')">Chat</a>
  <a href="#" onclick="showPage('agents')">Agents</a>
  <a href="#" onclick="showPage('system')">System</a>
  <a href="#" onclick="showPage('config')">Config</a>
</nav>
<div class="main" id="content"></div>

<script>
let currentPage='overview';
const token=new URLSearchParams(window.location.search).get('token')||'';
function api(path,opts){return fetch('/api/'+path+(token?'?token='+token:''),opts).then(r=>r.json())}
function showPage(p){currentPage=p;document.querySelectorAll('nav a').forEach(a=>{a.className=a.textContent.toLowerCase().includes(p)?'active':''});render()}

async function render(){
  const el=document.getElementById('content');
  if(currentPage==='overview'){
    const [s,h]=await Promise.all([api('status'),api('health')]);
    document.getElementById('status-badge').textContent=h.ollama_connected?'Connected':'Disconnected';
    document.getElementById('status-badge').style.background=h.ollama_connected?'#238636':'#da3633';
    let tempHtml='';
    if(h.cpu_temp){
      const cls=h.cpu_temp>75?'temp-crit':h.cpu_temp>60?'temp-warn':'';
      tempHtml=`<div class="card"><h3>CPU Temp</h3><div class="value ${cls}">${h.cpu_temp.toFixed(1)}°C</div></div>`;
    }
    el.innerHTML=`
      <div class="grid">
        <div class="card"><h3>Status</h3><div class="value green">${s.status}</div></div>
        <div class="card"><h3>Agents</h3><div class="value">${s.agents}</div></div>
        <div class="card"><h3>Uptime</h3><div class="value">${Math.floor(s.uptime/60)}m</div></div>
        <div class="card"><h3>Model</h3><div class="value" style="font-size:16px">${h.model||'N/A'}</div></div>
        ${tempHtml}
        <div class="card"><h3>Ollama</h3><div class="value ${h.ollama_connected?'green':'red'}">${h.ollama_connected?'Online':'Offline'}</div></div>
      </div>`;
  } else if(currentPage==='chat'){
    el.innerHTML=`
      <div class="section"><h2>Chat</h2>
        <div class="chat-box"><input id="msg" placeholder="Message..." onkeydown="if(event.key==='Enter')sendMsg()"><button onclick="sendMsg()">Send</button></div>
        <div class="messages" id="msgs"></div>
      </div>`;
  } else if(currentPage==='agents'){
    const d=await api('agents');
    let rows=d.agents.map(a=>`<div class="card"><h3>${a.name}</h3><div style="color:#8b949e;font-size:13px">${a.role}</div><div style="margin-top:8px;font-size:12px">${a.tools} tools</div></div>`).join('');
    el.innerHTML=`<div class="grid">${rows||'<p>No agents registered</p>'}</div>`;
  } else if(currentPage==='system'){
    const h=await api('health');
    el.innerHTML=`
      <div class="section"><h2>System Health</h2>
        <table>
          <tr><td>Ollama</td><td><span class="tag ${h.ollama_connected?'pass':'fail'}">${h.ollama_connected?'Connected':'Disconnected'}</span></td><td>${h.ollama_url||''}</td></tr>
          <tr><td>Model</td><td>${h.model||'None'}</td><td></td></tr>
          <tr><td>CPU Temp</td><td>${h.cpu_temp?h.cpu_temp.toFixed(1)+'°C':'N/A'}</td><td>${h.cpu_temp>75?'⚠ High!':''}</td></tr>
          <tr><td>Memory</td><td>${h.memory_used_mb||'?'}MB / ${h.memory_total_mb||'?'}MB</td><td>${h.memory_percent||'?'}%</td></tr>
        </table>
      </div>`;
  } else if(currentPage==='config'){
    const d=await api('config');
    el.innerHTML=`<div class="section"><h2>Configuration</h2><pre>${JSON.stringify(d,null,2)}</pre></div>`;
  }
}

async function sendMsg(){
  const input=document.getElementById('msg');
  const msg=input.value.trim();if(!msg)return;input.value='';
  const msgs=document.getElementById('msgs');
  msgs.innerHTML+=`<div class="msg user">You: ${msg}</div>`;
  msgs.innerHTML+=`<div class="msg" id="thinking" style="color:#484f58">Thinking...</div>`;
  try{
    const r=await api('chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:msg})});
    document.getElementById('thinking').remove();
    msgs.innerHTML+=`<div class="msg assistant">Agent: ${r.response||r.error||'No response'}<div class="meta">${(r.duration||0).toFixed(1)}s · ${r.tool_calls||0} tools</div></div>`;
  }catch(e){document.getElementById('thinking').remove();msgs.innerHTML+=`<div class="msg" style="color:#f85149">Error: ${e}</div>`}
  msgs.scrollTop=msgs.scrollHeight;
}

render();setInterval(()=>{if(currentPage==='overview'||currentPage==='system')render()},10000);
</script>
</body></html>"""


# ─── API Routes ───────────────────────────────────

async def homepage(request: Request) -> HTMLResponse:
    return HTMLResponse(DASHBOARD_HTML)


async def api_status(request: Request) -> JSONResponse:
    if not _check_auth(request):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    return JSONResponse({
        "status": "running",
        "version": "0.1.0",
        "uptime": time.time() - _start_time,
        "agents": len(_agents),
        "conversations": len(_conversations),
    })


async def api_agents(request: Request) -> JSONResponse:
    if not _check_auth(request):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    agents = [
        {"name": a.name, "role": a.role, "tools": len(a.tool_registry)}
        for a in _agents.values()
    ]
    return JSONResponse({"agents": agents})


async def api_chat(request: Request) -> JSONResponse:
    if not _check_auth(request):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    try:
        body = await request.json()
        message = body.get("message", "")
        agent_name = body.get("agent", "default")

        agent = _agents.get(agent_name) or (list(_agents.values())[0] if _agents else None)
        if not agent:
            return JSONResponse({"error": "No agents available"}, status_code=400)

        result = await agent.run(message)
        _conversations.append({"user": message, "agent": agent.name, "response": result.output, "time": time.time()})

        return JSONResponse({
            "response": result.output,
            "status": result.status.value,
            "duration": result.duration_seconds,
            "tool_calls": result.tool_calls_made,
        })
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


async def api_config(request: Request) -> JSONResponse:
    if not _check_auth(request):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    if _config:
        return JSONResponse(_config.model_dump())
    return JSONResponse({})


async def api_health(request: Request) -> JSONResponse:
    if not _check_auth(request):
        return JSONResponse({"error": "unauthorized"}, status_code=401)

    from paiclawmini.llm.client import LLMClient
    llm_config = _config.llm if _config else None
    client = LLMClient(llm_config)
    connected = await client.health_check()
    await client.close()

    # Pi system info
    cpu_temp = None
    memory_used = memory_total = memory_pct = None
    try:
        from pathlib import Path
        temp_path = Path("/sys/class/thermal/thermal_zone0/temp")
        if temp_path.exists():
            cpu_temp = int(temp_path.read_text().strip()) / 1000
    except Exception:
        pass

    try:
        import re
        with open("/proc/meminfo") as f:
            meminfo = f.read()
        total = int(re.search(r"MemTotal:\s+(\d+)", meminfo).group(1))
        available = int(re.search(r"MemAvailable:\s+(\d+)", meminfo).group(1))
        memory_total = total // 1024
        memory_used = (total - available) // 1024
        memory_pct = round((total - available) * 100 / total)
    except Exception:
        pass

    return JSONResponse({
        "ollama_connected": connected,
        "ollama_url": llm_config.base_url if llm_config else "http://localhost:11434/v1",
        "model": llm_config.model if llm_config else "tinyllama",
        "cpu_temp": cpu_temp,
        "memory_used_mb": memory_used,
        "memory_total_mb": memory_total,
        "memory_percent": memory_pct,
    })


# ─── App ──────────────────────────────────────────

app = Starlette(
    routes=[
        Route("/", homepage),
        Route("/api/status", api_status),
        Route("/api/agents", api_agents),
        Route("/api/chat", api_chat, methods=["POST"]),
        Route("/api/config", api_config),
        Route("/api/health", api_health),
    ],
)


def run_dashboard(host: str = "0.0.0.0", port: int = 8421) -> None:
    """Start the dashboard server."""
    uvicorn.run(app, host=host, port=port, log_level="warning")
