from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from app.config import settings
from app.db.models import SessionLocal, Trace


class TraceLogger:
    def log(self, event_type: str, payload: dict[str, Any], conversation_id: str | None = None) -> str:
        trace_id = str(uuid.uuid4())
        with SessionLocal() as db:
            db.add(
                Trace(
                    id=trace_id,
                    conversation_id=conversation_id,
                    event_type=event_type,
                    payload=payload,
                )
            )
            db.commit()
        return trace_id

    def list_traces(self, limit: int = 100, conversation_id: str | None = None) -> list[Trace]:
        with SessionLocal() as db:
            q = db.query(Trace).order_by(Trace.created_at.desc())
            if conversation_id:
                q = q.filter(Trace.conversation_id == conversation_id)
            return q.limit(limit).all()

    def get_trace(self, trace_id: str) -> Trace | None:
        with SessionLocal() as db:
            return db.get(Trace, trace_id)

    def export_jsonl(self, path: Path | None = None, limit: int = 1000) -> Path:
        out = path or (settings.data_dir / "traces_export.jsonl")
        out.parent.mkdir(parents=True, exist_ok=True)
        rows = self.list_traces(limit=limit)
        with out.open("w", encoding="utf-8") as handle:
            for row in reversed(rows):
                record = {
                    "id": row.id,
                    "conversation_id": row.conversation_id,
                    "event_type": row.event_type,
                    "payload": row.payload,
                    "created_at": row.created_at.isoformat(),
                }
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        return out
