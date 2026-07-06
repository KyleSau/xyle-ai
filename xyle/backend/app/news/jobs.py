from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime, timezone

from app.db.models import SessionLocal
from app.news.claim_extraction import extract_claims_from_article
from app.news.clustering import cluster_articles
from app.news.digest_writer import write_digest
from app.news.fetcher import collect_articles
from app.news.publisher import publish_digest
from app.news.sources.youtube import fetch_youtube_videos
from app.news.store import NewsStore, load_yaml
from app.news.verification import verify_story_claims

logger = logging.getLogger("xyle.news.jobs")


async def run_news_job(job_id: str, run_type: str = "manual") -> None:
    store = NewsStore()
    store.update_job(job_id, status="collecting", started_at=datetime.now(timezone.utc), error_message=None)
    try:
        articles = await collect_articles(store)
        if not articles:
            raise RuntimeError("No articles collected — check RSS/network configuration")

        store.update_job(job_id, status="clustering")
        clusters = cluster_articles(articles, store, job_id=job_id)

        # Persist articles linked to clusters
        for item in clusters:
            cluster_id = item["cluster"].id
            for article in item["articles"]:
                store.save_article(
                    {
                        "title": article.title,
                        "url": article.url,
                        "publisher": article.publisher,
                        "published_at": article.published_at,
                        "raw_text": article.raw_text,
                        "cleaned_text": article.summary,
                        "summary": article.summary[:500],
                        "category": article.category,
                        "canonical_story_id": cluster_id,
                    }
                )

        store.update_job(job_id, status="verifying")
        noise_filtered = []
        reddit_pulse = []
        for item in clusters:
            if item["cluster"].status != "selected":
                if item["cluster"].rejection_reason:
                    noise_filtered.append(item["cluster"].rejection_reason + ": " + item["cluster"].title[:80])
                continue
            lead = item["articles"][0]
            if lead.source_name.startswith("reddit:"):
                reddit_pulse.append(
                    {
                        "subreddit": lead.publisher.replace("r/", ""),
                        "title": lead.title,
                        "score": 0,
                        "url": lead.url,
                    }
                )
            claims = extract_claims_from_article(lead, max_claims=2)
            verified = await verify_story_claims(claims, context=lead.title)
            for v in verified:
                claim_row = store.save_claim(
                    {
                        "story_cluster_id": item["cluster"].id,
                        "claim_text": v["claim_text"],
                        "claim_type": v.get("claim_type", "fact"),
                        "confidence": v["confidence"],
                        "confidence_explanation": v["confidence_explanation"],
                        "primary_source_available": v.get("primary_source_available", False),
                    }
                )
                for ev in v.get("evidence", [])[:3]:
                    store.save_claim_evidence(
                        {
                            "claim_id": claim_row.id,
                            "source_type": "web",
                            "supports_or_contradicts": ev.get("relation", "contextual"),
                            "quote": ev.get("quote"),
                            "explanation": ev.get("title"),
                        }
                    )

        # Attach relevant YouTube videos (channel RSS, no API key needed).
        featured_videos = await _attach_videos(clusters, store)

        store.update_job(job_id, status="writing")
        markdown, metadata = await write_digest(
            run_type=run_type,
            clusters=clusters,
            noise_filtered=noise_filtered,
            reddit_pulse=reddit_pulse,
            store=store,
        )
        metadata["hero_image_url"] = _digest_hero_image(clusters)
        metadata["featured_videos"] = featured_videos
        digest = publish_digest(job_id=job_id, run_type=run_type, markdown=markdown, metadata=metadata, store=store)
        store.update_job(
            job_id,
            status="published",
            finished_at=datetime.now(timezone.utc),
        )
        logger.info("Published news digest %s", digest.slug)
    except Exception as exc:
        logger.exception("News job failed")
        store.update_job(
            job_id,
            status="failed",
            error_message=str(exc),
            finished_at=datetime.now(timezone.utc),
        )
        raise


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]{4,}", (text or "").lower())}


async def _attach_videos(clusters: list[dict], store: NewsStore) -> list[dict]:
    """Fetch configured YouTube channel videos and attach relevant ones to clusters."""
    prefs = load_yaml("news_preferences.yaml")
    if not prefs.get("include_youtube_context", True):
        return []
    yt_config = load_yaml("youtube_sources.yaml")
    channels = yt_config.get("channels", [])
    if not channels:
        return []
    try:
        videos = await asyncio.to_thread(fetch_youtube_videos, channels)
    except Exception:  # noqa: BLE001
        logger.warning("YouTube context fetch failed", exc_info=True)
        return []
    if not videos:
        return []

    selected = [c for c in clusters if c["cluster"].status == "selected"]
    featured: list[dict] = []
    used_ids: set[str] = set()
    for item in selected:
        cluster = item["cluster"]
        cluster_tokens = _tokenize(f"{cluster.title} {cluster.short_summary or ''}")
        scored: list[tuple[int, dict]] = []
        for v in videos:
            overlap = len(cluster_tokens & _tokenize(v["title"]))
            category_bonus = 2 if v.get("category") and v["category"] == cluster.category else 0
            score = overlap + category_bonus
            if score >= 2:
                scored.append((score, v))
        scored.sort(key=lambda x: x[0], reverse=True)
        chosen = [v for _, v in scored[:2]]
        if chosen:
            store.update_cluster_metadata(cluster.id, {"videos": chosen})
            for v in chosen:
                if v["video_id"] not in used_ids:
                    used_ids.add(v["video_id"])
                    featured.append(v)
    return featured[:6]


def _digest_hero_image(clusters: list[dict]) -> str | None:
    selected = [c for c in clusters if c["cluster"].status == "selected"]
    selected.sort(key=lambda c: c["cluster"].importance_score, reverse=True)
    for item in selected:
        hero = (item["cluster"].story_metadata or {}).get("hero_image_url")
        if hero:
            return hero
    return None


def enqueue_news_job(run_type: str = "manual") -> str:
    store = NewsStore()
    job = store.create_job(run_type=run_type)
    asyncio.create_task(run_news_job(job.id, run_type=run_type))
    return job.id
