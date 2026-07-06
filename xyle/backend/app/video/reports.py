from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.config import settings
from app.news.extractor import markdown_to_html
from app.video.claim_extraction import extract_claims_from_text
from app.video.comment_analysis import aggregate_comment_stats, analyze_comments_batch
from app.video.comments import fetch_top_comments
from app.video.scoring import compute_crap_meter, crap_label
from app.video.store import VideoStore, extract_video_id
from app.video.transcripts import fetch_transcript
from app.video.verification import verify_video_claims
from app.video.youtube_client import fetch_video_metadata_api


async def analyze_youtube_video(url_or_id: str, *, category: str = "general") -> dict[str, Any]:
    video_id = extract_video_id(url_or_id)
    if not video_id:
        raise ValueError("Invalid YouTube URL or video ID")

    store = VideoStore()
    job = store.create_job(video_id)
    store.update_job(job.id, status="running", started_at=datetime.now(timezone.utc))

    try:
        meta = await fetch_video_metadata_api(video_id, settings.youtube_api_key)
        video = store.save_video(
            {
                **meta,
                "category": category,
                "analysis_status": "running",
            }
        )

        transcript_payload = await fetch_transcript(video_id)
        store.save_transcript({"video_id": video.id, **transcript_payload})
        text_basis = transcript_payload.get("text") or f"{video.title}\n\n{video.description or ''}"

        comment_meta = await fetch_top_comments(video_id, video_db_id=video.id, store=store)
        comments = store.list_comments(video.id)
        analyses_rows = await analyze_comments_batch(comments, store)
        analyses = store.list_comment_analyses(video.id)
        comment_stats = aggregate_comment_stats(analyses, comments, store, video.id)
        comment_stats.update(comment_meta)

        claims = extract_claims_from_text(text_basis, max_claims=6)
        saved_claims = []
        for claim in claims:
            saved_claims.append(store.save_claim({"video_id": video.id, **claim}))
        verified = await verify_video_claims(
            [{"claim_text": c.claim_text, "claim_type": c.claim_type, "transcript_evidence": c.transcript_evidence} for c in saved_claims],
            context=video.title,
        )
        for claim_row, v in zip(saved_claims, verified):
            store.save_verification(
                {
                    "claim_id": claim_row.id,
                    "verdict": v["verdict"],
                    "confidence_explanation": v["confidence_explanation"],
                    "sources_checked_count": v.get("sources_checked_count", 0),
                    "primary_source_available": v.get("primary_source_available", False),
                }
            )

        score = compute_crap_meter(
            verifications=verified,
            comment_stats=comment_stats,
            metadata={"title": video.title, "description": video.description},
            transcript_source=transcript_payload.get("source", "unavailable"),
        )
        store.save_score({"video_id": video.id, **score, "score_breakdown": score})

        markdown = _render_report_markdown(video, score, verified, comment_stats, transcript_payload)
        report = store.save_report(
            {
                "video_id": video.id,
                "markdown": markdown,
                "html": markdown_to_html(markdown),
                "report_metadata": {"comment_stats": comment_stats, "score": score},
            }
        )
        store.save_video({"youtube_video_id": video_id, "analysis_status": "complete"})
        store.update_job(job.id, status="complete", finished_at=datetime.now(timezone.utc))

        return {
            "ok": True,
            "job_id": job.id,
            "video_id": video.id,
            "youtube_video_id": video_id,
            "report_id": report.id,
            "score": score,
        }
    except Exception as exc:
        store.update_job(job.id, status="failed", error_message=str(exc), finished_at=datetime.now(timezone.utc))
        raise


def _render_report_markdown(video, score, verifications, comment_stats, transcript) -> str:
    lines = [
        f"# {video.title}",
        "",
        f"**Crap Meter:** 💩 {score['crap_percentage']}% — {score['label']}",
        f"**Verdict:** {score['recommendation'].replace('_', ' ')}",
        "",
        "## Summary",
        score["summary"],
        "",
        "## Transcript status",
        f"- Source: {transcript.get('source')}",
        f"- Notes: {transcript.get('confidence_notes')}",
        "",
        "## Claim verification",
    ]
    for v in verifications:
        lines.append(f"- **{v['claim_text'][:120]}** — {v['verdict']} ({v['confidence_explanation']})")
    lines.extend(
        [
            "",
            "## Comment analysis",
            f"_Among {comment_stats.get('comments_analyzed', 0)} analyzed comments (YouTube total reported: {comment_stats.get('total_reported', 'unknown')}). Not representative public opinion._",
            f"- Fetch mode: {comment_stats.get('mode')}",
            f"- Sampled: {comment_stats.get('sampled')}",
            "",
        ]
    )
    return "\n".join(lines)
