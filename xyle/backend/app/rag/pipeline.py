from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import lancedb
import pyarrow as pa
from sentence_transformers import SentenceTransformer

from app.config import settings
from app.db.models import IndexedFile, SessionLocal


class RAGPipeline:
    TABLE = "chunks"

    def __init__(self) -> None:
        self.db = lancedb.connect(str(settings.lance_dir))
        self._embedder: SentenceTransformer | None = None
        self._ensure_table()

    @property
    def embedder(self) -> SentenceTransformer:
        if self._embedder is None:
            self._embedder = SentenceTransformer(settings.embedding_model)
        return self._embedder

    def _ensure_table(self) -> None:
        if self.TABLE not in self.db.table_names():
            schema = pa.schema(
                [
                    ("id", pa.string()),
                    ("file_id", pa.string()),
                    ("filename", pa.string()),
                    ("source_type", pa.string()),
                    ("page_number", pa.int32()),
                    ("chunk_index", pa.int32()),
                    ("char_start", pa.int32()),
                    ("char_end", pa.int32()),
                    ("text", pa.string()),
                    ("vector", pa.list_(pa.float32(), 384)),
                    ("created_at", pa.string()),
                ]
            )
            self.db.create_table(self.TABLE, schema=schema)

    def _table(self):
        return self.db.open_table(self.TABLE)

    def parse_file(self, path: Path, source_type: str) -> list[dict[str, Any]]:
        if source_type == "pdf":
            import fitz

            chunks = []
            with fitz.open(path) as doc:
                for page_num, page in enumerate(doc, start=1):
                    text = page.get_text("text").strip()
                    if text:
                        chunks.extend(self._chunk_text(text, page_number=page_num))
            return chunks
        text = path.read_text(encoding="utf-8", errors="replace")
        return self._chunk_text(text)

    def _chunk_text(self, text: str, page_number: int | None = None, chunk_size: int = 800, overlap: int = 100) -> list[dict]:
        chunks = []
        start = 0
        idx = 0
        while start < len(text):
            end = min(start + chunk_size, len(text))
            piece = text[start:end].strip()
            if piece:
                chunks.append(
                    {
                        "chunk_index": idx,
                        "page_number": page_number or 0,
                        "char_start": start,
                        "char_end": end,
                        "text": piece,
                    }
                )
                idx += 1
            if end >= len(text):
                break
            start = end - overlap
        return chunks

    def index_file(self, file_id: str, filename: str, path: Path, source_type: str) -> int:
        chunks = self.parse_file(path, source_type)
        if not chunks:
            return 0
        vectors = self.embedder.encode([c["text"] for c in chunks]).tolist()
        rows = []
        now = datetime.now(timezone.utc).isoformat()
        for chunk, vector in zip(chunks, vectors):
            rows.append(
                {
                    "id": str(uuid.uuid4()),
                    "file_id": file_id,
                    "filename": filename,
                    "source_type": source_type,
                    "page_number": chunk["page_number"],
                    "chunk_index": chunk["chunk_index"],
                    "char_start": chunk["char_start"],
                    "char_end": chunk["char_end"],
                    "text": chunk["text"],
                    "vector": vector,
                    "created_at": now,
                }
            )
        self._table().add(rows)
        with SessionLocal() as db:
            record = db.get(IndexedFile, file_id)
            if record:
                record.status = "indexed"
                record.chunk_count = len(rows)
                db.commit()
        return len(rows)

    def search(self, query: str, top_k: int = 5) -> list[dict[str, Any]]:
        table = self._table()
        try:
            if table.count_rows() == 0:
                return []
        except Exception:
            return []
        table = self._table()
        vector = self.embedder.encode([query])[0].tolist()
        results = (
            table
            .search(vector)
            .limit(top_k)
            .to_list()
        )
        return [
            {
                "file_id": r["file_id"],
                "filename": r["filename"],
                "source_type": r["source_type"],
                "page_number": r["page_number"],
                "chunk_index": r["chunk_index"],
                "text": r["text"],
                "score": r.get("_distance"),
            }
            for r in results
        ]

    def search_file(self, file_id: str, query: str, top_k: int = 8) -> list[dict[str, Any]]:
        table = self._table()
        try:
            if table.count_rows() == 0:
                return []
        except Exception:
            return []
        vector = self.embedder.encode([query])[0].tolist()
        results = (
            table
            .search(vector)
            .where(f"file_id = '{file_id}'")
            .limit(top_k)
            .to_list()
        )
        return [
            {
                "file_id": r["file_id"],
                "filename": r["filename"],
                "source_type": r["source_type"],
                "page_number": r["page_number"],
                "chunk_index": r["chunk_index"],
                "text": r["text"],
                "score": r.get("_distance"),
            }
            for r in results
        ]

    def delete_file(self, file_id: str) -> None:
        table = self._table()
        table.delete(f"file_id = '{file_id}'")
