"""
Tool — Base tool abstraction for PaiClawMini agents.

Identical to PaiClaw's tool system for cross-compatibility.
"""

from __future__ import annotations

import inspect
import asyncio
import functools
from typing import Any, Callable, Optional, get_type_hints

from pydantic import BaseModel, Field


class ToolParameter(BaseModel):
    """Schema for a single tool parameter."""

    name: str
    type: str = "string"
    description: str = ""
    required: bool = True
    enum: Optional[list[str]] = None
    default: Any = None


class Tool(BaseModel):
    """A tool that agents can invoke."""

    name: str
    description: str
    parameters: list[ToolParameter] = Field(default_factory=list)
    category: str = "general"
    requires_network: bool = False
    requires_filesystem: bool = False
    is_dangerous: bool = False
    _fn: Optional[Callable] = None

    model_config = {"arbitrary_types_allowed": True}

    def set_function(self, fn: Callable) -> None:
        object.__setattr__(self, "_fn", fn)

    async def execute(self, **kwargs) -> Any:
        fn = object.__getattribute__(self, "_fn")
        if fn is None:
            raise RuntimeError(f"Tool '{self.name}' has no function attached")
        if asyncio.iscoroutinefunction(fn):
            return await fn(**kwargs)
        return await asyncio.get_event_loop().run_in_executor(None, functools.partial(fn, **kwargs))

    def to_openai_schema(self) -> dict[str, Any]:
        """Convert to OpenAI function-calling format."""
        properties = {}
        required = []
        for p in self.parameters:
            prop: dict[str, Any] = {"type": p.type, "description": p.description}
            if p.enum:
                prop["enum"] = p.enum
            properties[p.name] = prop
            if p.required:
                required.append(p.name)

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            },
        }


def tool(
    name: Optional[str] = None,
    description: Optional[str] = None,
    category: str = "general",
    requires_network: bool = False,
    requires_filesystem: bool = False,
    is_dangerous: bool = False,
) -> Callable:
    """Decorator to create a Tool from a function."""

    def decorator(fn: Callable) -> Tool:
        tool_name = name or fn.__name__
        tool_desc = description or fn.__doc__ or f"Tool: {tool_name}"

        # Extract parameters from type hints
        hints = get_type_hints(fn)
        sig = inspect.signature(fn)
        params = []

        type_map = {
            str: "string", int: "integer", float: "number",
            bool: "boolean", list: "array", dict: "object",
        }

        for param_name, param in sig.parameters.items():
            if param_name in ("self", "cls"):
                continue
            param_type = hints.get(param_name, str)
            json_type = type_map.get(param_type, "string")
            is_required = param.default is inspect.Parameter.empty
            params.append(ToolParameter(
                name=param_name, type=json_type,
                description=f"Parameter: {param_name}",
                required=is_required,
                default=None if is_required else param.default,
            ))

        t = Tool(
            name=tool_name, description=tool_desc.strip(),
            parameters=params, category=category,
            requires_network=requires_network,
            requires_filesystem=requires_filesystem,
            is_dangerous=is_dangerous,
        )
        t.set_function(fn)
        return t

    return decorator
