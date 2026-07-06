from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import (
    ResearchCitationRecord,
    ResearchEventRecord,
    ResearchJobRecord,
    ResearchNoteRecord,
    ResearchPlanRecord,
    ResearchReportRecord,
    ResearchSourceRecord,
    SessionLocal,
)
from app.research.schema import ResearchPlanData


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ResearchStore:
    def create_job(
        self,
        *,
        user_query: str,
        depth: str,
        source_config: dict,
        source_preferences: dict,
        conversation_id: str | None = None,
    ) -> ResearchJobRecord:
        with SessionLocal() as db:
            job = ResearchJobRecord(
                user_query=user_query,
                status="queued",
                depth=depth,
                source_config=source_config,
                source_preferences=source_preferences,
                conversation_id=conversation_id,
                stats={},
            )
            db.add(job)
            db.commit()
            db.refresh(job)
            return job

    def get_job(self, job_id: str) -> ResearchJobRecord | None:
        with SessionLocal() as db:
            return db.get(ResearchJobRecord, job_id)

    def update_job(self, job_id: str, **fields: Any) -> None:
        with SessionLocal() as db:
            job = db.get(ResearchJobRecord, job_id)
            if not job:
                return
            for key, value in fields.items():
                setattr(job, key, value)
            job.updated_at = _utcnow()
            db.commit()

    def merge_stats(self, job_id: str, patch: dict[str, Any]) -> None:
        with SessionLocal() as db:
            job = db.get(ResearchJobRecord, job_id)
            if not job:
                return
            stats = dict(job.stats or {})
            stats.update(patch)
            job.stats = stats
            job.updated_at = _utcnow()
            db.commit()

    def save_plan(self, job_id: str, plan: ResearchPlanData) -> ResearchPlanRecord:
        with SessionLocal() as db:
            row = ResearchPlanRecord(
                job_id=job_id,
                objective=plan.objective,
                assumptions=plan.assumptions,
                subquestions=plan.subquestions,
                search_queries=plan.search_queries,
                source_preferences=plan.source_preferences,
                expected_output_format=plan.expected_output_format,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def get_plan(self, job_id: str) -> ResearchPlanRecord | None:
        with SessionLocal() as db:
            return (
                db.query(ResearchPlanRecord)
                .filter(ResearchPlanRecord.job_id == job_id)
                .order_by(ResearchPlanRecord.created_at.desc())
                .first()
            )

    def add_event(
        self,
        job_id: str,
        event_type: str,
        message: str,
        metadata: dict | None = None,
    ) -> ResearchEventRecord:
        with SessionLocal() as db:
            row = ResearchEventRecord(
                job_id=job_id,
                event_type=event_type,
                message=message,
                event_metadata=metadata or {},
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def list_events(self, job_id: str, after_id: str | None = None) -> list[ResearchEventRecord]:
        with SessionLocal() as db:
            q = db.query(ResearchEventRecord).filter(ResearchEventRecord.job_id == job_id)
            if after_id:
                anchor = db.get(ResearchEventRecord, after_id)
                if anchor:
                    q = q.filter(ResearchEventRecord.created_at > anchor.created_at)
            return q.order_by(ResearchEventRecord.created_at.asc()).all()

    def add_source(self, **fields: Any) -> ResearchSourceRecord:
        with SessionLocal() as db:
            row = ResearchSourceRecord(**fields)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def list_sources(self, job_id: str) -> list[ResearchSourceRecord]:
        with SessionLocal() as db:
            return (
                db.query(ResearchSourceRecord)
                .filter(ResearchSourceRecord.job_id == job_id)
                .order_by(ResearchSourceRecord.created_at.asc())
                .all()
            )

    def count_sources(self, job_id: str) -> int:
        with SessionLocal() as db:
            return db.query(ResearchSourceRecord).filter(ResearchSourceRecord.job_id == job_id).count()

    def update_source(self, source_id: str, **fields: Any) -> None:
        with SessionLocal() as db:
            row = db.get(ResearchSourceRecord, source_id)
            if not row:
                return
            for key, value in fields.items():
                setattr(row, key, value)
            db.commit()

    def add_note(self, **fields: Any) -> ResearchNoteRecord:
        with SessionLocal() as db:
            row = ResearchNoteRecord(**fields)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def list_notes(self, job_id: str) -> list[ResearchNoteRecord]:
        with SessionLocal() as db:
            return (
                db.query(ResearchNoteRecord)
                .filter(ResearchNoteRecord.job_id == job_id)
                .order_by(ResearchNoteRecord.created_at.asc())
                .all()
            )

    def add_citation(self, **fields: Any) -> ResearchCitationRecord:
        with SessionLocal() as db:
            row = ResearchCitationRecord(**fields)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def list_citations(self, job_id: str) -> list[ResearchCitationRecord]:
        with SessionLocal() as db:
            return db.query(ResearchCitationRecord).filter(ResearchCitationRecord.job_id == job_id).all()

    def save_report(self, job_id: str, markdown: str, sources_used: list, debug: dict) -> ResearchReportRecord:
        with SessionLocal() as db:
            row = ResearchReportRecord(
                job_id=job_id,
                markdown=markdown,
                sources_used=sources_used,
                debug=debug,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            job = db.get(ResearchJobRecord, job_id)
            if job:
                job.final_report_id = row.id
                job.updated_at = _utcnow()
                db.commit()
            return row

    def get_report(self, job_id: str) -> ResearchReportRecord | None:
        with SessionLocal() as db:
            job = db.get(ResearchJobRecord, job_id)
            if not job or not job.final_report_id:
                return (
                    db.query(ResearchReportRecord)
                    .filter(ResearchReportRecord.job_id == job_id)
                    .order_by(ResearchReportRecord.created_at.desc())
                    .first()
                )
            return db.get(ResearchReportRecord, job.final_report_id)

    def is_cancelled(self, job_id: str) -> bool:
        job = self.get_job(job_id)
        return bool(job and job.status == "cancelled")


research_store = ResearchStore()
