"""Web RAG: embed *successfully fetched* web pages and search over them.

Embeds page snapshots into a dedicated LanceDB table (`web_chunks`) with rich
per-chunk metadata. Embedding is gated by quality rules so we never index mock
pages, empty/blocked pages, search snippets, or duplicates.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any

import lancedb
import pyarrow as pa
from sentence_transformers import SentenceTransformer

from app.config import settings
from app.web.cache import SnapshotView

WEB_TABLE = "web_chunks"
EMBED_DIM = 384

_BLOCKED_RE = re.compile(
    r"(enable javascript|are you a robot|access denied|403 forbidden|"
    r"sign in to continue|verify you are human|captcha|please enable cookies|"
    r"unusual traffic|request blocked)",
    re.I,
)
_MOCK_RE = re.compile(r"(example\.org|example\.com|mock page content)", re.I)

# Domains/source types we actively want to embed when fetched successfully.
_QUALITY_SOURCE_TYPES = {"web", "pdf", "transcript", "youtube", "reddit", "docs", "article"}


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def should_embed(view: SnapshotView) -> tuple[bool, str]:
    """Decide whether a snapshot is worth embedding. Returns (ok, reason)."""
    text = (view.cleaned_text or "").strip()
    if view.source_quality == "mock" or _MOCK_RE.search(view.url) or _MOCK_RE.search(text[:500]):
        return False, "mock source"
    if not text:
        return False, "empty page"
    if len(text) < settings.web_rag_min_chars:
        return False, "snippet only / too short"
    if _BLOCKED_RE.search(text[:1000]) and len(text) < 1500:
        return False, "blocked/login/captcha page"
    return True, "ok"


class WebRagIndex:
    def __init__(self, embedder: SentenceTransformer | None = None) -> None:
        self.db = lancedb.connect(str(settings.lance_dir))
        self._embedder = embedder
        self._ensure_table()

    @property
    def embedder(self) -> SentenceTransformer:
        if self._embedder is None:
            self._embedder = SentenceTransformer(settings.embedding_model)
        return self._embedder

    def _ensure_table(self) -> None:
        if WEB_TABLE not in self.db.table_names():
            schema = pa.schema(
                [
                    ("id", pa.string()),
                    ("source_id", pa.string()),
                    ("url", pa.string()),
                    ("title", pa.string()),
                    ("domain", pa.string()),
                    ("fetched_at", pa.string()),
                    ("published_at", pa.string()),
                    ("freshness_class", pa.string()),
                    ("source_quality", pa.string()),
                    ("content_hash", pa.string()),
                    ("expires_at", pa.string()),
                    ("chunk_index", pa.int32()),
                    ("text", pa.string()),
                    ("vector", pa.list_(pa.float32(), EMBED_DIM)),
                    ("created_at", pa.string()),
                ]
            )
            self.db.create_table(WEB_TABLE, schema=schema)

    def _table(self):
        return self.db.open_table(WEB_TABLE)

    @staticmethod
    def _chunk_text(text: str, chunk_size: int = 800, overlap: int = 100) -> list[str]:
        chunks: list[str] = []
        start = 0
        while start < len(text):
            end = min(start + chunk_size, len(text))
            piece = text[start:end].strip()
            if piece:
                chunks.append(piece)
            if end >= len(text):
                break
            start = end - overlap
        return chunks

    def _hash_already_indexed(self, content_hash: str) -> bool:
        try:
            table = self._table()
            if table.count_rows() == 0:
                return False
            safe = content_hash.replace("'", "")
            rows = table.search().where(f"content_hash = '{safe}'").limit(1).to_list()
            return len(rows) > 0
        except Exception:
            return False

    def index_snapshot(self, view: SnapshotView, *, expires_at_iso: str = "") -> tuple[int, str]:
        """Embed a snapshot. Returns (chunks_added, reason). 0 if skipped."""
        ok, reason = should_embed(view)
        if not ok:
            return 0, reason
        if self._hash_already_indexed(view.content_hash):
            return 0, "duplicate (already embedded)"

        pieces = self._chunk_text(view.cleaned_text)
        if not pieces:
            return 0, "no chunks"
        vectors = self.embedder.encode(pieces).tolist()
        now = datetime.now(timezone.utc).isoformat()
        rows: list[dict[str, Any]] = []
        for i, (piece, vector) in enumerate(zip(pieces, vectors)):
            rows.append(
                {
                    "id": str(uuid.uuid4()),
                    "source_id": view.id,
                    "url": view.url,
                    "title": view.title,
                    "domain": view.domain,
                    "fetched_at": view.fetched_at,
                    "published_at": view.published_at or "",
                    "freshness_class": view.freshness_class,
                    "source_quality": view.source_quality,
                    "content_hash": view.content_hash,
                    "expires_at": expires_at_iso,
                    "chunk_index": i,
                    "text": piece,
                    "vector": vector,
                    "created_at": now,
                }
            )
        self._table().add(rows)
        return len(rows), "ok"

    def search(self, query: str, top_k: int = 5, *, include_stale: bool = True) -> list[dict[str, Any]]:
        try:
            table = self._table()
            if table.count_rows() == 0:
                return []
        except Exception:
            return []
        vector = self.embedder.encode([query])[0].tolist()
        results = table.search(vector).limit(top_k * 2).to_list()
        now_iso = _now().isoformat()
        out: list[dict[str, Any]] = []
        for r in results:
            expires = r.get("expires_at") or ""
            stale = bool(expires and expires <= now_iso)
            if stale and not include_stale:
                continue
            out.append(
                {
                    "sourceId": r.get("source_id"),
                    "url": r.get("url"),
                    "title": r.get("title"),
                    "domain": r.get("domain"),
                    "fetchedAt": r.get("fetched_at"),
                    "publishedAt": r.get("published_at") or None,
                    "freshnessClass": r.get("freshness_class"),
                    "sourceQuality": r.get("source_quality"),
                    "contentHash": r.get("content_hash"),
                    "text": r.get("text"),
                    "score": r.get("_distance"),
                    "isStale": stale,
                }
            )
            if len(out) >= top_k:
                break
        return out
