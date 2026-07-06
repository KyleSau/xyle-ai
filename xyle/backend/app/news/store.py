from __future__ import annotations

import hashlib
import re
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import desc, select

from app.config import settings
from app.db.models import SessionLocal
from app.db.product_models import (
    NewsArticle,
    NewsClaim,
    NewsClaimEvidence,
    NewsDigest,
    NewsJob,
    NewsSource,
    NewsStoryCluster,
    RedditComment,
    RedditPost,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:120] or str(uuid.uuid4())[:8]


class NewsStore:
    def create_job(self, run_type: str = "manual") -> NewsJob:
        with SessionLocal() as db:
            job = NewsJob(run_type=run_type, status="queued")
            db.add(job)
            db.commit()
            db.refresh(job)
            return job

    def get_job(self, job_id: str) -> NewsJob | None:
        with SessionLocal() as db:
            return db.get(NewsJob, job_id)

    def update_job(self, job_id: str, **fields: Any) -> None:
        with SessionLocal() as db:
            job = db.get(NewsJob, job_id)
            if not job:
                return
            for k, v in fields.items():
                setattr(job, k, v)
            db.commit()

    def upsert_source(self, data: dict[str, Any]) -> NewsSource:
        with SessionLocal() as db:
            existing = db.scalar(select(NewsSource).where(NewsSource.url == data["url"]))
            if existing:
                for k, v in data.items():
                    if hasattr(existing, k):
                        setattr(existing, k, v)
                db.commit()
                db.refresh(existing)
                return existing
            row = NewsSource(**data)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def save_article(self, data: dict[str, Any]) -> NewsArticle:
        content_hash = data.get("content_hash") or hashlib.sha256(
            (data.get("url", "") + data.get("title", "")).encode()
        ).hexdigest()[:32]
        with SessionLocal() as db:
            existing = db.scalar(select(NewsArticle).where(NewsArticle.content_hash == content_hash))
            if existing:
                return existing
            row = NewsArticle(**{**data, "content_hash": content_hash})
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def save_cluster(self, data: dict[str, Any]) -> NewsStoryCluster:
        with SessionLocal() as db:
            row = NewsStoryCluster(**data)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def update_cluster_metadata(self, cluster_id: str, metadata: dict[str, Any]) -> None:
        """Merge keys into a cluster's story_metadata JSON."""
        with SessionLocal() as db:
            row = db.get(NewsStoryCluster, cluster_id)
            if not row:
                return
            merged = dict(row.story_metadata or {})
            merged.update(metadata)
            row.story_metadata = merged
            db.commit()

    def list_clusters(self, *, status: str | None = "selected", limit: int = 50) -> list[NewsStoryCluster]:
        with SessionLocal() as db:
            q = select(NewsStoryCluster).order_by(desc(NewsStoryCluster.importance_score)).limit(limit)
            if status:
                q = q.where(NewsStoryCluster.status == status)
            return list(db.scalars(q))

    def list_clusters_for_job(
        self, job_id: str, *, status: str | None = "selected", limit: int = 50
    ) -> list[NewsStoryCluster]:
        """Clusters produced by a single news run, so a digest only shows its own stories."""
        with SessionLocal() as db:
            q = (
                select(NewsStoryCluster)
                .where(NewsStoryCluster.job_id == job_id)
                .order_by(desc(NewsStoryCluster.importance_score))
                .limit(limit)
            )
            if status:
                q = q.where(NewsStoryCluster.status == status)
            return list(db.scalars(q))

    def save_digest(self, data: dict[str, Any]) -> NewsDigest:
        with SessionLocal() as db:
            row = NewsDigest(**data)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def get_digest_by_slug(self, slug: str) -> NewsDigest | None:
        with SessionLocal() as db:
            return db.scalar(select(NewsDigest).where(NewsDigest.slug == slug))

    def list_digests(self, *, limit: int = 30, category: str | None = None) -> list[NewsDigest]:
        with SessionLocal() as db:
            q = select(NewsDigest).where(NewsDigest.status == "published").order_by(desc(NewsDigest.published_at)).limit(limit)
            return list(db.scalars(q))

    def latest_digest(self) -> NewsDigest | None:
        with SessionLocal() as db:
            return db.scalar(
                select(NewsDigest)
                .where(NewsDigest.status == "published")
                .order_by(desc(NewsDigest.published_at))
                .limit(1)
            )

    def articles_for_cluster(self, cluster_id: str) -> list[NewsArticle]:
        with SessionLocal() as db:
            return list(db.scalars(select(NewsArticle).where(NewsArticle.canonical_story_id == cluster_id)))

    def reddit_for_cluster(self, cluster_id: str) -> list[RedditPost]:
        with SessionLocal() as db:
            return list(db.scalars(select(RedditPost).where(RedditPost.canonical_story_id == cluster_id)))

    def save_reddit_post(self, data: dict[str, Any]) -> RedditPost:
        with SessionLocal() as db:
            existing = db.scalar(select(RedditPost).where(RedditPost.reddit_post_id == data["reddit_post_id"]))
            if existing:
                return existing
            row = RedditPost(**data)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def save_claim(self, data: dict[str, Any]) -> NewsClaim:
        with SessionLocal() as db:
            row = NewsClaim(**data)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def save_claim_evidence(self, data: dict[str, Any]) -> NewsClaimEvidence:
        with SessionLocal() as db:
            row = NewsClaimEvidence(**data)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row

    def list_sources(self) -> list[NewsSource]:
        with SessionLocal() as db:
            return list(db.scalars(select(NewsSource).order_by(NewsSource.name)))


def load_yaml(name: str) -> dict[str, Any]:
    path = settings.news_config_path / name
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
