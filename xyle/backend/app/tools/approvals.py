from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from app.db.models import PendingToolCall, SessionLocal


class ToolApprovalStore:
    def create_pending(
        self,
        *,
        conversation_id: str,
        trace_id: str,
        tool_name: str,
        tool_args: dict[str, Any],
        risk_level: str,
    ) -> PendingToolCall:
        with SessionLocal() as db:
            row = PendingToolCall(
                id=str(uuid.uuid4()),
                conversation_id=conversation_id,
                trace_id=trace_id,
                tool_name=tool_name,
                tool_args=tool_args,
                risk_level=risk_level,
                status="pending",
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def get(self, approval_id: str) -> PendingToolCall | None:
        with SessionLocal() as db:
            return db.get(PendingToolCall, approval_id)

    def list_pending(self, conversation_id: str) -> list[PendingToolCall]:
        with SessionLocal() as db:
            return (
                db.query(PendingToolCall)
                .filter(
                    PendingToolCall.conversation_id == conversation_id,
                    PendingToolCall.status == "pending",
                )
                .order_by(PendingToolCall.created_at.asc())
                .all()
            )

    def resolve(self, approval_id: str, approved: bool) -> PendingToolCall | None:
        with SessionLocal() as db:
            row = db.get(PendingToolCall, approval_id)
            if not row:
                return None
            row.status = "approved" if approved else "denied"
            row.resolved_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(row)
            return row
