"""
LongTermMemory — Persistent JSON-backed memory for PaiClawMini.

No ChromaDB dependency — uses pure keyword search for Pi.
"""

from __future__ import annotations

import json
import time
import uuid
import logging
from pathlib import Path
from typing import Any, Optional
from dataclasses import dataclass, field, asdict

logger = logging.getLogger("paiclawmini.memory.long_term")


@dataclass
class MemoryRecord:
    id: str
    content: str
    category: str = "general"
    importance: float = 0.5
    created_at: float = field(default_factory=time.time)
    metadata: dict[str, Any] = field(default_factory=dict)


class LongTermMemory:
    """
    Persistent JSON-backed memory with keyword search.

    All data stored locally at ~/.paiclawmini/memory/
    No external dependencies required.
    """

    def __init__(self, persist_dir: str = "~/.paiclawmini/memory", max_items: int = 5000):
        self.persist_dir = Path(persist_dir).expanduser()
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.max_items = max_items
        self._store_path = self.persist_dir / "long_term.json"
        self._records: dict[str, MemoryRecord] = {}
        self._load()

    def add(
        self,
        content: str,
        category: str = "general",
        importance: float = 0.5,
        metadata: Optional[dict] = None,
        record_id: Optional[str] = None,
    ) -> str:
        """Add a memory record. Returns its ID."""
        rid = record_id or str(uuid.uuid4())[:12]
        record = MemoryRecord(id=rid, content=content, category=category, importance=importance, metadata=metadata or {})
        self._records[rid] = record

        # Evict oldest if over capacity
        if len(self._records) > self.max_items:
            oldest = min(self._records.values(), key=lambda r: r.created_at)
            del self._records[oldest.id]

        self._save()
        return rid

    def search(self, query: str, top_k: int = 5) -> list[MemoryRecord]:
        """Keyword-based search across all records."""
        query_words = set(query.lower().split())
        scored = []
        for record in self._records.values():
            content_lower = record.content.lower()
            matches = sum(1 for w in query_words if w in content_lower)
            if matches > 0:
                score = (matches / len(query_words)) * (0.5 + record.importance * 0.5)
                scored.append((score, record))
        scored.sort(reverse=True, key=lambda x: x[0])
        return [r for _, r in scored[:top_k]]

    def get(self, record_id: str) -> Optional[MemoryRecord]:
        return self._records.get(record_id)

    def delete(self, record_id: str) -> bool:
        if record_id in self._records:
            del self._records[record_id]
            self._save()
            return True
        return False

    def list_all(self, category: Optional[str] = None) -> list[MemoryRecord]:
        records = list(self._records.values())
        if category:
            records = [r for r in records if r.category == category]
        return sorted(records, key=lambda r: r.created_at, reverse=True)

    def clear(self) -> None:
        self._records.clear()
        self._save()

    @property
    def size(self) -> int:
        return len(self._records)

    def _save(self) -> None:
        data = {rid: asdict(r) for rid, r in self._records.items()}
        self._store_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def _load(self) -> None:
        if self._store_path.exists():
            try:
                data = json.loads(self._store_path.read_text(encoding="utf-8"))
                for rid, rdata in data.items():
                    self._records[rid] = MemoryRecord(**rdata)
            except Exception as e:
                logger.warning(f"Failed to load long-term memory: {e}")
