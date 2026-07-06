from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.news.jobs import enqueue_news_job, run_news_job
from app.news.dates import format_brief_date, format_brief_datetime
from app.news.store import NewsStore

router = APIRouter(prefix="/api/news", tags=["news"])
store = NewsStore()


class RunNewsRequest(BaseModel):
    run_type: str = "manual"


@router.get("/latest")
def latest_digest():
    digest = store.latest_digest()
    if not digest:
        return {"ok": True, "digest": None, "message": "No published brief yet. Run POST /api/news/run."}
    return {"ok": True, "digest": _digest_payload(digest)}


@router.get("/digests")
def list_digests(limit: int = Query(30, ge=1, le=100), category: str | None = None):
    rows = store.list_digests(limit=limit, category=category)
    return {"ok": True, "digests": [_digest_summary(d) for d in rows]}


@router.get("/digests/{slug}")
def get_digest(slug: str):
    digest = store.get_digest_by_slug(slug)
    if not digest:
        raise HTTPException(404, "Digest not found")
    # Stories are scoped to the run that produced this digest. Older digests
    # (created before clusters tracked their job) fall back to the global list.
    clusters: list = []
    if digest.job_id:
        clusters = store.list_clusters_for_job(digest.job_id, status="selected", limit=30)
    if not clusters:
        clusters = store.list_clusters(status="selected", limit=30)
    clusters = _dedupe_clusters(clusters)
    return {
        "ok": True,
        "digest": _digest_payload(digest),
        "stories": [_cluster_payload(c) for c in clusters[:20]],
    }


def _dedupe_clusters(clusters: list) -> list:
    """Drop repeated stories (same slug/title) so old + new runs don't double up."""
    seen: set[str] = set()
    unique: list = []
    for c in clusters:
        key = (c.slug or c.title or "").strip().lower()
        if key and key in seen:
            continue
        seen.add(key)
        unique.append(c)
    return unique


@router.post("/run")
async def run_news(req: RunNewsRequest):
    job = store.create_job(run_type=req.run_type)
    await run_news_job(job.id, run_type=req.run_type)
    job = store.get_job(job.id)
    digest = store.latest_digest()
    return {
        "ok": job.status == "published",
        "job_id": job.id,
        "status": job.status,
        "error": job.error_message,
        "digest": _digest_payload(digest) if digest else None,
    }


@router.get("/jobs/{job_id}")
def get_job(job_id: str):
    job = store.get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return {
        "ok": True,
        "job": {
            "id": job.id,
            "run_type": job.run_type,
            "status": job.status,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "finished_at": job.finished_at.isoformat() if job.finished_at else None,
            "error_message": job.error_message,
        },
    }


@router.get("/sources")
def list_sources():
    rows = store.list_sources()
    return {
        "ok": True,
        "sources": [
            {
                "id": s.id,
                "name": s.name,
                "type": s.type,
                "url": s.url,
                "enabled": s.enabled,
                "category": s.category,
                "credibility_tier": s.credibility_tier,
            }
            for s in rows
        ],
    }


def _digest_summary(d):
    meta = d.digest_metadata or {}
    return {
        "id": d.id,
        "title": d.title,
        "slug": d.slug,
        "run_type": d.run_type,
        "date": d.digest_date.isoformat(),
        "date_display": meta.get("date_display") or format_brief_date(d.digest_date),
        "published_at": d.published_at.isoformat() if d.published_at else None,
        "published_at_display": meta.get("published_at_display")
        or (format_brief_datetime(d.published_at) if d.published_at else None),
        "metadata": meta,
    }


def _digest_payload(d):
    if not d:
        return None
    return {
        **_digest_summary(d),
        "markdown": d.markdown,
        "html": d.html,
        "status": d.status,
    }


def _cluster_payload(c):
    meta = c.story_metadata or {}
    reddit = store.reddit_for_cluster(c.id)

    # Prefer the richer sources stored in metadata (they include image_url);
    # fall back to persisted articles for older digests.
    meta_sources = meta.get("sources") or []
    if meta_sources:
        sources = [
            {
                "title": s.get("title"),
                "url": s.get("url"),
                "publisher": s.get("publisher"),
                "image_url": s.get("image_url"),
            }
            for s in meta_sources[:5]
        ]
    else:
        articles = store.articles_for_cluster(c.id)
        sources = [
            {"title": a.title, "url": a.url, "publisher": a.publisher, "image_url": None}
            for a in articles[:5]
        ]

    return {
        "id": c.id,
        "title": c.title,
        "slug": c.slug,
        "category": c.category,
        "short_summary": c.short_summary,
        "importance_score": c.importance_score,
        "confidence": _confidence_label(c),
        "image_url": meta.get("hero_image_url"),
        "sources": sources,
        "videos": meta.get("videos") or [],
        "reddit_pulse": [
            {"subreddit": r.subreddit, "title": r.title, "url": r.url, "score": r.score}
            for r in reddit[:3]
        ],
        "metadata": meta,
    }


def _confidence_label(cluster) -> str:
    if cluster.evidence_strength_score >= 0.75:
        return "likely_true"
    if cluster.evidence_strength_score >= 0.55:
        return "partially_confirmed"
    return "single_source_unverified"
