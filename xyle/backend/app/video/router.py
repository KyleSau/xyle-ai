from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.video.reports import analyze_youtube_video
from app.video.scoring import crap_label
from app.video.store import VideoStore, extract_video_id

router = APIRouter(prefix="/api/video", tags=["video-intelligence"])
store = VideoStore()


class AnalyzeVideoRequest(BaseModel):
    url: str
    category: str = "general"


@router.post("/analyze")
async def analyze_video(req: AnalyzeVideoRequest):
    try:
        result = await analyze_youtube_video(req.url, category=req.category)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, f"Video analysis failed: {exc}") from exc
    return result


@router.get("/feed")
def video_feed(
    limit: int = Query(20, ge=1, le=100),
    category: str | None = None,
    sort: str = Query("newest"),
):
    videos = store.list_feed(limit=limit, category=category, sort=sort)
    items = []
    for video in videos:
        score = store.get_score(video.id)
        items.append(_video_card(video, score))
    if sort == "highest_crap":
        items.sort(key=lambda x: x["crap_meter"]["percentage"], reverse=True)
    elif sort == "lowest_crap":
        items.sort(key=lambda x: x["crap_meter"]["percentage"])
    return {"ok": True, "items": items}


@router.get("/{video_id}")
def get_video(video_id: str):
    video = _resolve_video(video_id)
    score = store.get_score(video.id)
    transcript = store.get_transcript(video.id)
    claims = store.list_claims(video.id)
    verifications = store.list_verifications(video.id)
    ver_map = {v.claim_id: v for v in verifications}
    clusters = store.list_comment_clusters(video.id)
    analyses = store.list_comment_analyses(video.id)
    return {
        "ok": True,
        "video": _video_detail(video, score, transcript),
        "claims": [
            {
                "id": c.id,
                "claim_text": c.claim_text,
                "claim_type": c.claim_type,
                "transcript_evidence": c.transcript_evidence,
                "verification": _verification_payload(ver_map.get(c.id)),
            }
            for c in claims
        ],
        "comment_clusters": [
            {
                "topic_label": cl.topic_label,
                "summary": cl.summary,
                "comment_count": cl.comment_count,
                "sentiment_distribution": cl.sentiment_distribution_json,
                "stance_distribution": cl.stance_distribution_json,
            }
            for cl in clusters
        ],
        "comment_stats": _comment_stats(analyses),
    }


@router.get("/{video_id}/comments")
def get_comments(video_id: str, limit: int = Query(100, ge=1, le=500)):
    video = _resolve_video(video_id)
    comments = store.list_comments(video.id, limit=limit)
    return {
        "ok": True,
        "comments_analyzed": len(store.list_comment_analyses(video.id)),
        "comments": [
            {
                "id": c.id,
                "text": c.text,
                "like_count": c.like_count,
                "is_reply": c.is_reply,
            }
            for c in comments
        ],
    }


@router.get("/{video_id}/report")
def get_report(video_id: str):
    video = _resolve_video(video_id)
    report = store.get_report(video.id)
    if not report:
        raise HTTPException(404, "Report not found")
    return {"ok": True, "report": {"markdown": report.markdown, "html": report.html, "metadata": report.report_metadata}}


@router.post("/{video_id}/refresh-comments")
async def refresh_comments(video_id: str):
    video = _resolve_video(video_id)
    from app.video.comments import fetch_top_comments
    from app.video.comment_analysis import analyze_comments_batch

    meta = await fetch_top_comments(video.youtube_video_id, video_db_id=video.id, store=store)
    comments = store.list_comments(video.id)
    await analyze_comments_batch(comments, store)
    return {"ok": True, "meta": meta}


@router.get("/jobs/{job_id}")
def get_job(job_id: str):
    job = store.get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return {
        "ok": True,
        "job": {
            "id": job.id,
            "youtube_video_id": job.youtube_video_id,
            "status": job.status,
            "error_message": job.error_message,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        },
    }


def _resolve_video(video_id: str):
    video = store.get_video_by_youtube_id(video_id)
    if not video:
        video = store.get_video_by_youtube_id(extract_video_id(video_id) or "")
    if not video:
        from app.db.models import SessionLocal
        from app.db.product_models import YouTubeVideo
        with SessionLocal() as db:
            video = db.get(YouTubeVideo, video_id)
    if not video:
        raise HTTPException(404, "Video not found")
    return video


def _video_card(video, score):
    crap = score.crap_percentage if score else 50
    return {
        "id": video.id,
        "youtube_video_id": video.youtube_video_id,
        "title": video.title,
        "channel_name": video.channel_name,
        "thumbnail_url": video.thumbnail_url,
        "category": video.category,
        "embed_url": video.embed_url,
        "crap_meter": {
            "percentage": crap,
            "label": crap_label(crap),
            "emoji": "💩",
        },
        "recommendation": score.recommendation if score else "research_more",
    }


def _video_detail(video, score, transcript):
    crap = score.crap_percentage if score else 50
    return {
        "id": video.id,
        "youtube_video_id": video.youtube_video_id,
        "url": video.url,
        "title": video.title,
        "description": video.description,
        "channel_name": video.channel_name,
        "published_at": video.published_at,
        "thumbnail_url": video.thumbnail_url,
        "embed_url": video.embed_url,
        "view_count": video.view_count,
        "comment_count": video.comment_count,
        "category": video.category,
        "transcript_status": transcript.source if transcript else "unavailable",
        "crap_meter": {
            "percentage": crap,
            "label": crap_label(crap),
            "emoji": "💩",
            "breakdown": score.score_breakdown if score else {},
        },
        "recommendation": score.recommendation if score else "research_more",
        "summary": score.summary if score else None,
    }


def _verification_payload(v):
    if not v:
        return None
    return {
        "verdict": v.verdict,
        "confidence_explanation": v.confidence_explanation,
        "sources_checked_count": v.sources_checked_count,
        "primary_source_available": v.primary_source_available,
    }


def _comment_stats(analyses):
    if not analyses:
        return {"comments_analyzed": 0}
    from collections import Counter

    return {
        "comments_analyzed": len(analyses),
        "sentiment": dict(Counter(a.sentiment for a in analyses)),
        "stance": dict(Counter(a.stance_toward_video for a in analyses)),
        "emotion": dict(Counter(a.emotion for a in analyses)),
        "toxicity": dict(Counter(a.toxicity for a in analyses)),
    }
