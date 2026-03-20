"""
LLMClient — Lightweight client for Ollama and OpenAI-compatible APIs.

Defaults to Ollama at localhost:11434. Also supports LMStudio and
any OpenAI-compatible endpoint.

Optimized for Pi:
    - Longer timeouts (inference is slower on ARM)
    - Streaming by default (lower peak memory)
    - Smaller context windows
    - Native Ollama API support alongside OpenAI-compat
"""

from __future__ import annotations

import json
import logging
from typing import Any, Optional

import httpx

from paiclawmini.config import LLMConfig

logger = logging.getLogger("paiclawmini.llm")


class LLMClient:
    """
    Client for local LLM inference via Ollama or any OpenAI-compatible API.

    Example:
        client = LLMClient()  # Connects to Ollama at localhost:11434
        response = await client.chat([
            {"role": "user", "content": "Hello!"}
        ])
    """

    def __init__(self, config: Optional[LLMConfig] = None):
        self.config = config or LLMConfig()
        self._client = httpx.AsyncClient(
            base_url=self.config.base_url,
            timeout=httpx.Timeout(self.config.timeout, connect=15.0),
            headers={"Authorization": f"Bearer {self.config.api_key}"},
        )

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: Optional[list[dict]] = None,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        stream: bool = False,
        **kwargs,
    ) -> dict[str, Any]:
        """
        Send a chat completion request.

        Uses the OpenAI-compatible endpoint (/v1/chat/completions) which
        Ollama supports natively since v0.1.14+.
        """
        payload: dict[str, Any] = {
            "model": model or self.config.model,
            "messages": messages,
            "temperature": temperature if temperature is not None else self.config.temperature,
            "max_tokens": max_tokens or self.config.max_tokens,
            "stream": stream,
        }

        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        payload.update(kwargs)

        if stream:
            return await self._stream_chat(payload)
        else:
            response = await self._client.post("/chat/completions", json=payload)
            response.raise_for_status()
            return response.json()

    async def chat_native(
        self,
        model: Optional[str] = None,
        prompt: str = "",
        system: str = "",
        stream: bool = False,
    ) -> dict[str, Any]:
        """
        Use Ollama's native /api/generate endpoint directly.

        Useful for simple prompts where OpenAI format is overkill.
        """
        # Native API is at the root, not under /v1
        base = self.config.base_url.replace("/v1", "")

        async with httpx.AsyncClient(base_url=base, timeout=self.config.timeout) as client:
            payload = {
                "model": model or self.config.model,
                "prompt": prompt,
                "stream": stream,
            }
            if system:
                payload["system"] = system

            if stream:
                collected = ""
                async with client.stream("POST", "/api/generate", json=payload) as resp:
                    async for line in resp.aiter_lines():
                        if line:
                            try:
                                chunk = json.loads(line)
                                collected += chunk.get("response", "")
                                if chunk.get("done"):
                                    break
                            except json.JSONDecodeError:
                                continue
                return {"response": collected}
            else:
                response = await client.post("/api/generate", json=payload)
                response.raise_for_status()
                return response.json()

    async def _stream_chat(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Collect streaming response into a single response dict."""
        collected_content = ""
        collected_tool_calls = []
        model = payload.get("model", "")

        async with self._client.stream("POST", "/chat/completions", json=payload) as resp:
            async for line in resp.aiter_lines():
                if not line or not line.startswith("data: "):
                    continue
                data = line[6:]
                if data.strip() == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                    delta = chunk.get("choices", [{}])[0].get("delta", {})

                    if "content" in delta and delta["content"]:
                        collected_content += delta["content"]

                    if "tool_calls" in delta:
                        for tc in delta["tool_calls"]:
                            idx = tc.get("index", 0)
                            while len(collected_tool_calls) <= idx:
                                collected_tool_calls.append({"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                            if "id" in tc:
                                collected_tool_calls[idx]["id"] = tc["id"]
                            if "function" in tc:
                                if "name" in tc["function"]:
                                    collected_tool_calls[idx]["function"]["name"] = tc["function"]["name"]
                                if "arguments" in tc["function"]:
                                    collected_tool_calls[idx]["function"]["arguments"] += tc["function"]["arguments"]
                except json.JSONDecodeError:
                    continue

        # Build response in standard format
        message: dict[str, Any] = {"role": "assistant", "content": collected_content}
        if collected_tool_calls:
            message["tool_calls"] = collected_tool_calls

        return {
            "choices": [{"message": message, "finish_reason": "tool_calls" if collected_tool_calls else "stop"}],
            "model": model,
            "usage": {},
        }

    async def models(self) -> list[dict[str, Any]]:
        """List available models from Ollama."""
        try:
            # Try native Ollama endpoint first
            base = self.config.base_url.replace("/v1", "")
            async with httpx.AsyncClient(base_url=base, timeout=15.0) as client:
                response = await client.get("/api/tags")
                if response.status_code == 200:
                    data = response.json()
                    return data.get("models", [])
        except Exception:
            pass

        # Fall back to OpenAI-compat
        try:
            response = await self._client.get("/models")
            if response.status_code == 200:
                data = response.json()
                return data.get("data", [])
        except Exception:
            pass

        return []

    async def pull_model(self, model_name: str) -> bool:
        """Pull a model via Ollama's native API."""
        try:
            base = self.config.base_url.replace("/v1", "")
            async with httpx.AsyncClient(base_url=base, timeout=600.0) as client:
                response = await client.post("/api/pull", json={"name": model_name, "stream": False})
                return response.status_code == 200
        except Exception as e:
            logger.error(f"Failed to pull model {model_name}: {e}")
            return False

    async def health_check(self) -> bool:
        """Check if Ollama is running and responsive."""
        try:
            base = self.config.base_url.replace("/v1", "")
            async with httpx.AsyncClient(base_url=base, timeout=5.0) as client:
                response = await client.get("/")
                return response.status_code == 200
        except Exception:
            return False

    async def close(self) -> None:
        """Close the HTTP client."""
        await self._client.aclose()
