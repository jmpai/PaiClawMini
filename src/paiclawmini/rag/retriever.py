"""
DocumentRetriever — Lightweight keyword-based RAG for PaiClawMini.

No ChromaDB, no sentence-transformers, no heavy dependencies.
Uses TF-IDF-inspired keyword scoring for retrieval.
Chunks are smaller (256 chars) to fit Pi's limited context windows.
"""

from __future__ import annotations

import json
import hashlib
import logging
import math
from collections import Counter
from pathlib import Path
from typing import Any, Optional
from dataclasses import dataclass, field

logger = logging.getLogger("paiclawmini.rag")


@dataclass
class Document:
    id: str
    content: str
    source: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Chunk:
    id: str
    content: str
    document_id: str
    source: str
    chunk_index: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
    score: float = 0.0


class DocumentRetriever:
    """
    Lightweight document retrieval using keyword scoring.

    No vector DB required — runs entirely in memory with JSON persistence.
    Designed for Pi's limited RAM and CPU.

    Example:
        retriever = DocumentRetriever()
        retriever.index_directory("~/documents")
        results = retriever.search("how to configure wifi", top_k=3)
        context = retriever.format_context(results)
    """

    def __init__(
        self,
        persist_dir: str = "~/.paiclawmini/rag",
        chunk_size: int = 256,
        chunk_overlap: int = 30,
    ):
        self.persist_dir = Path(persist_dir).expanduser()
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self._chunks: list[Chunk] = []
        self._index_path = self.persist_dir / "index.json"
        self._load_index()

    def index_file(self, path: str) -> int:
        """Index a single file. Returns chunk count."""
        file_path = Path(path).expanduser().resolve()
        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {path}")

        # Skip large files (>500KB on Pi)
        if file_path.stat().st_size > 500_000:
            logger.warning(f"Skipping large file: {file_path} ({file_path.stat().st_size} bytes)")
            return 0

        content = self._read_file(file_path)
        if not content:
            return 0

        doc_id = hashlib.md5(str(file_path).encode()).hexdigest()[:12]
        doc = Document(id=doc_id, content=content, source=str(file_path))
        chunks = self._chunk_document(doc)
        self._chunks.extend(chunks)
        self._save_index()

        logger.info(f"Indexed {file_path.name}: {len(chunks)} chunks")
        return len(chunks)

    def index_directory(self, directory: str, extensions: Optional[list[str]] = None) -> int:
        """Index all supported files recursively."""
        dir_path = Path(directory).expanduser().resolve()
        if not dir_path.is_dir():
            raise NotADirectoryError(f"Not a directory: {directory}")

        supported = extensions or [".txt", ".md", ".py", ".json", ".csv", ".yaml", ".yml", ".conf", ".cfg", ".log"]
        total = 0
        for ext in supported:
            for file_path in dir_path.rglob(f"*{ext}"):
                try:
                    total += self.index_file(str(file_path))
                except Exception as e:
                    logger.warning(f"Failed to index {file_path}: {e}")
        return total

    def index_text(self, text: str, source: str = "inline") -> int:
        """Index raw text."""
        doc_id = hashlib.md5(text[:50].encode()).hexdigest()[:12]
        doc = Document(id=doc_id, content=text, source=source)
        chunks = self._chunk_document(doc)
        self._chunks.extend(chunks)
        self._save_index()
        return len(chunks)

    def search(self, query: str, top_k: int = 3) -> list[Chunk]:
        """Search using TF-IDF-inspired keyword scoring."""
        query_words = self._tokenize(query)
        if not query_words:
            return []

        # Compute IDF (inverse document frequency)
        doc_count = len(self._chunks)
        idf = {}
        for word in query_words:
            df = sum(1 for c in self._chunks if word in self._tokenize(c.content))
            idf[word] = math.log((doc_count + 1) / (df + 1)) + 1 if doc_count > 0 else 1

        # Score each chunk
        scored = []
        for chunk in self._chunks:
            chunk_words = self._tokenize(chunk.content)
            chunk_counter = Counter(chunk_words)
            score = 0.0
            for word in query_words:
                tf = chunk_counter.get(word, 0) / max(len(chunk_words), 1)
                score += tf * idf.get(word, 1)
            if score > 0:
                chunk.score = score
                scored.append((score, chunk))

        scored.sort(reverse=True, key=lambda x: x[0])
        return [c for _, c in scored[:top_k]]

    def format_context(self, chunks: list[Chunk]) -> str:
        """Format retrieved chunks for LLM context injection."""
        if not chunks:
            return ""
        parts = ["## Retrieved Context\n"]
        for i, chunk in enumerate(chunks, 1):
            source = Path(chunk.source).name if chunk.source else "unknown"
            parts.append(f"### [{i}] {source}")
            parts.append(chunk.content)
            parts.append("")
        return "\n".join(parts)

    # ─── Internal ─────────────────────────────

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        """Simple word tokenizer with stopword removal."""
        stopwords = {"the", "a", "an", "is", "are", "was", "were", "in", "on", "at", "to", "for", "of", "and", "or", "but", "not", "with", "this", "that", "it", "be", "as", "by", "from"}
        words = text.lower().split()
        return [w.strip(".,!?;:'\"()[]{}") for w in words if w.strip(".,!?;:'\"()[]{}") and w.lower() not in stopwords]

    def _read_file(self, path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            logger.warning(f"Could not read {path}: {e}")
            return ""

    def _chunk_document(self, doc: Document) -> list[Chunk]:
        text = doc.content
        chunks = []
        start = 0
        idx = 0
        while start < len(text):
            end = start + self.chunk_size
            chunk_text = text[start:end]
            if end < len(text):
                last_break = max(chunk_text.rfind("."), chunk_text.rfind("\n"))
                if last_break > self.chunk_size * 0.5:
                    chunk_text = chunk_text[:last_break + 1]
                    end = start + last_break + 1
            chunks.append(Chunk(
                id=f"{doc.id}_c{idx}", content=chunk_text.strip(),
                document_id=doc.id, source=doc.source, chunk_index=idx,
            ))
            start = end - self.chunk_overlap
            idx += 1
        return chunks

    def _save_index(self) -> None:
        data = [{"id": c.id, "content": c.content, "document_id": c.document_id, "source": c.source, "chunk_index": c.chunk_index} for c in self._chunks]
        self._index_path.write_text(json.dumps(data), encoding="utf-8")

    def _load_index(self) -> None:
        if self._index_path.exists():
            try:
                data = json.loads(self._index_path.read_text(encoding="utf-8"))
                self._chunks = [Chunk(**d) for d in data]
            except Exception as e:
                logger.warning(f"Failed to load RAG index: {e}")

    @property
    def chunk_count(self) -> int:
        return len(self._chunks)
