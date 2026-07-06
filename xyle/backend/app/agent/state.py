from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.db.models import AgentApprovalRecord, AgentEventRecord, AgentJobRecord, SessionLocal


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AgentStore:
    def create_job(self, *, goal: str, permission_mode: str, max_steps: int, conversation_id: str | None = None) -> AgentJobRecord:
        with SessionLocal() as db:
            job = AgentJobRecord(
                user_goal=goal,
                status="queued",
                permission_mode=permission_mode,
                max_steps=max_steps,
                conversation_id=conversation_id,
                job_metadata={},
            )
            db.add(job)
            db.commit()
            db.refresh(job)
            return job

    def get_job(self, job_id: str) -> AgentJobRecord | None:
        with SessionLocal() as db:
            return db.get(AgentJobRecord, job_id)

    def update_job(self, job_id: str, **fields: Any) -> None:
        with SessionLocal() as db:
            job = db.get(AgentJobRecord, job_id)
            if not job:
                return
            for key, value in fields.items():
                setattr(job, key, value)
            job.updated_at = _utcnow()
            db.commit()

    def add_event(self, job_id: str, event_type: str, message: str, metadata: dict | None = None) -> AgentEventRecord:
        with SessionLocal() as db:
            row = AgentEventRecord(
                job_id=job_id,
                event_type=event_type,
                message=message,
                event_metadata=metadata or {},
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def list_events(self, job_id: str, after_id: str | None = None) -> list[AgentEventRecord]:
        with SessionLocal() as db:
            q = db.query(AgentEventRecord).filter(AgentEventRecord.job_id == job_id)
            if after_id:
                anchor = db.get(AgentEventRecord, after_id)
                if anchor:
                    q = q.filter(AgentEventRecord.created_at > anchor.created_at)
            return q.order_by(AgentEventRecord.created_at.asc()).all()

    def create_approval(self, job_id: str, tool_name: str, action_summary: str, payload: dict) -> AgentApprovalRecord:
        with SessionLocal() as db:
            row = AgentApprovalRecord(
                job_id=job_id,
                tool_name=tool_name,
                action_summary=action_summary,
                payload=payload,
                status="pending",
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def resolve_approval(self, approval_id: str, approved: bool) -> AgentApprovalRecord | None:
        with SessionLocal() as db:
            row = db.get(AgentApprovalRecord, approval_id)
            if not row:
                return None
            row.status = "approved" if approved else "denied"
            row.resolved_at = _utcnow()
            db.commit()
            db.refresh(row)
            return row

    def pending_approval(self, job_id: str) -> AgentApprovalRecord | None:
        with SessionLocal() as db:
            return (
                db.query(AgentApprovalRecord)
                .filter(AgentApprovalRecord.job_id == job_id, AgentApprovalRecord.status == "pending")
                .order_by(AgentApprovalRecord.created_at.desc())
                .first()
            )

    def is_cancelled(self, job_id: str) -> bool:
        job = self.get_job(job_id)
        return bool(job and job.status == "cancelled")


agent_store = AgentStore()
