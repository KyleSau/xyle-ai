from __future__ import annotations

import hashlib
import re
import uuid
from datetime import datetime, timezone
from typing import Any

import yaml
from sqlalchemy import desc, select

from app.config import settings
from app.db.models import SessionLocal
from app.db.product_models import (
    VideoAnalysisJob,
    YouTubeClaimVerification,
    YouTubeComment,
    YouTubeCommentAnalysis,
    YouTubeCommentCluster,
    YouTubeTranscript,
    YouTubeVideo,
    YouTubeVideoClaim,
    YouTubeVideoReport,
    YouTubeVideoScore,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def extract_video_id(url_or_id: str) -> str | None:
    text = url_or_id.strip()
    if re.fullmatch(r"[a-zA-Z0-9_-]{11}", text):
        return text
    patterns = [
        r"(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/embed/)([a-zA-Z0-9_-]{11})",
        r"youtube\.com/shorts/([a-zA-Z0-9_-]{11})",
    ]
    for pattern in patterns:
        m = re.search(pattern, text)
        if m:
            return m.group(1)
    return None


class VideoStore:
    def create_job(self, youtube_video_id: str) -> VideoAnalysisJob:
        with SessionLocal() as db:
            job = VideoAnalysisJob(youtube_video_id=youtube_video_id, status="queued")
            db.add(job)
            db.commit()
            db.refresh(job)
            return job

    def get_job(self, job_id: str) -> VideoAnalysisJob | None:
        with SessionLocal() as db:
            return db.get(VideoAnalysisJob, job_id)

    def update_job(self, job_id: str, **fields: Any) -> None:
        with SessionLocal() as db:
            job = db.get(VideoAnalysisJob, job_id)
            if not job:
                return
            for k, v in fields.items():
                setattr(job, k, v)
            db.commit()

    def get_video_by_youtube_id(self, youtube_video_id: str) -> YouTubeVideo | None:
        with SessionLocal() as db:
            return db.scalar(select(YouTubeVideo).where(YouTubeVideo.youtube_video_id == youtube_video_id))

    def save_video(self, data: dict[str, Any]) -> YouTubeVideo:
        with SessionLocal() as db:
            existing = db.scalar(
                select(YouTubeVideo).where(YouTubeVideo.youtube_video_id == data["youtube_video_id"])
            )
            if existing:
                for k, v in data.items():
                    if hasattr(existing, k):
                        setattr(existing, k, v)
                db.commit()
                db.refresh(existing)
                return existing
            row = YouTubeVideo(**data)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def save_transcript(self, data: dict[str, Any]) -> YouTubeTranscript:
        with SessionLocal() as db:
            row = YouTubeTranscript(**data)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def get_transcript(self, video_id: str) -> YouTubeTranscript | None:
        with SessionLocal() as db:
            return db.scalar(
                select(YouTubeTranscript).where(YouTubeTranscript.video_id == video_id).order_by(desc(YouTubeTranscript.fetched_at))
            )

    def save_comment(self, data: dict[str, Any]) -> YouTubeComment:
        with SessionLocal() as db:
            existing = db.scalar(
                select(YouTubeComment).where(YouTubeComment.youtube_comment_id == data["youtube_comment_id"])
            )
            if existing:
                return existing
            row = YouTubeComment(**data)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def list_comments(self, video_id: str, *, limit: int = 500) -> list[YouTubeComment]:
        with SessionLocal() as db:
            return list(
                db.scalars(
                    select(YouTubeComment).where(YouTubeComment.video_id == video_id).limit(limit)
                )
            )

    def save_comment_analysis(self, data: dict[str, Any]) -> YouTubeCommentAnalysis:
        with SessionLocal() as db:
            row = YouTubeCommentAnalysis(**data)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def list_comment_analyses(self, video_id: str) -> list[YouTubeCommentAnalysis]:
        with SessionLocal() as db:
            comments = self.list_comments(video_id)
            ids = [c.id for c in comments]
            if not ids:
                return []
            return list(db.scalars(select(YouTubeCommentAnalysis).where(YouTubeCommentAnalysis.comment_id.in_(ids))))

    def save_comment_cluster(self, data: dict[str, Any]) -> YouTubeCommentCluster:
        with SessionLocal() as db:
            row = YouTubeCommentCluster(**data)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def list_comment_clusters(self, video_id: str) -> list[YouTubeCommentCluster]:
        with SessionLocal() as db:
            return list(db.scalars(select(YouTubeCommentCluster).where(YouTubeCommentCluster.video_id == video_id)))

    def save_claim(self, data: dict[str, Any]) -> YouTubeVideoClaim:
        with SessionLocal() as db:
            row = YouTubeVideoClaim(**data)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def list_claims(self, video_id: str) -> list[YouTubeVideoClaim]:
        with SessionLocal() as db:
            return list(db.scalars(select(YouTubeVideoClaim).where(YouTubeVideoClaim.video_id == video_id)))

    def save_verification(self, data: dict[str, Any]) -> YouTubeClaimVerification:
        with SessionLocal() as db:
            row = YouTubeClaimVerification(**data)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def list_verifications(self, video_id: str) -> list[YouTubeClaimVerification]:
        with SessionLocal() as db:
            claims = self.list_claims(video_id)
            ids = [c.id for c in claims]
            if not ids:
                return []
            return list(db.scalars(select(YouTubeClaimVerification).where(YouTubeClaimVerification.claim_id.in_(ids))))

    def save_score(self, data: dict[str, Any]) -> YouTubeVideoScore:
        with SessionLocal() as db:
            row = YouTubeVideoScore(**data)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def get_score(self, video_id: str) -> YouTubeVideoScore | None:
        with SessionLocal() as db:
            return db.scalar(
                select(YouTubeVideoScore).where(YouTubeVideoScore.video_id == video_id).order_by(desc(YouTubeVideoScore.created_at))
            )

    def save_report(self, data: dict[str, Any]) -> YouTubeVideoReport:
        with SessionLocal() as db:
            row = YouTubeVideoReport(**data)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def get_report(self, video_id: str) -> YouTubeVideoReport | None:
        with SessionLocal() as db:
            return db.scalar(
                select(YouTubeVideoReport).where(YouTubeVideoReport.video_id == video_id).order_by(desc(YouTubeVideoReport.created_at))
            )

    def list_feed(self, *, limit: int = 30, category: str | None = None, sort: str = "newest") -> list[YouTubeVideo]:
        with SessionLocal() as db:
            q = select(YouTubeVideo).where(YouTubeVideo.analysis_status == "complete")
            if category:
                q = q.where(YouTubeVideo.category == category)
            q = q.order_by(desc(YouTubeVideo.fetched_at)).limit(limit)
            return list(db.scalars(q))


def hash_author(name: str) -> str:
    return hashlib.sha256(name.encode()).hexdigest()[:16]


def load_youtube_sources() -> list[dict[str, Any]]:
    path = settings.news_config_path / "youtube_sources.yaml"
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return data.get("channels", [])
