"""
ShortTermMemory — Session-scoped sliding window memory.

Smaller default (50 items) than PaiClaw for Pi's limited RAM.
"""

from __future__ import annotations

import time
from collections import deque
from typing import Any, Optional
from dataclasses import dataclass, field


@dataclass
class MemoryItem:
    content: str
    category: str = "general"  # general | tool_result | observation | plan
    importance: float = 0.5  # 0.0 to 1.0
    timestamp: float = field(default_factory=time.time)
    metadata: dict[str, Any] = field(default_factory=dict)


class ShortTermMemory:
    """
    Sliding window memory for the current session.

    Automatically evicts oldest items when capacity is reached.
    Default 50 items on Pi (vs 100 on PaiClaw).
    """

    def __init__(self, max_items: int = 50):
        self.max_items = max_items
        self._items: deque[MemoryItem] = deque(maxlen=max_items)

    def add(self, content: str, category: str = "general", importance: float = 0.5, metadata: Optional[dict] = None) -> None:
        self._items.append(MemoryItem(content=content, category=category, importance=importance, metadata=metadata or {}))

    def get_recent(self, n: int = 10, category: Optional[str] = None) -> list[MemoryItem]:
        items = list(self._items)
        if category:
            items = [i for i in items if i.category == category]
        return items[-n:]

    def get_important(self, threshold: float = 0.7) -> list[MemoryItem]:
        return [i for i in self._items if i.importance >= threshold]

    def search(self, query: str) -> list[MemoryItem]:
        query_words = set(query.lower().split())
        results = []
        for item in self._items:
            matches = sum(1 for w in query_words if w in item.content.lower())
            if matches > 0:
                results.append((matches / len(query_words), item))
        results.sort(reverse=True, key=lambda x: x[0])
        return [item for _, item in results]

    def format_for_llm(self, max_items: int = 10) -> str:
        recent = self.get_recent(max_items)
        if not recent:
            return ""
        now = time.time()
        lines = ["## Working Memory\n"]
        for item in recent:
            age = int(now - item.timestamp)
            if age < 60:
                age_str = f"{age}s ago"
            elif age < 3600:
                age_str = f"{age // 60}m ago"
            else:
                age_str = f"{age // 3600}h ago"
            lines.append(f"- [{item.category}] ({age_str}) {item.content}")
        return "\n".join(lines)

    def clear(self) -> None:
        self._items.clear()

    @property
    def size(self) -> int:
        return len(self._items)

    def __len__(self) -> int:
        return len(self._items)
