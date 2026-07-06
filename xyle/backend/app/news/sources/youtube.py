"""
YouTube context for the news desk.

Fetches recent videos from configured channels using YouTube's public per-channel
RSS feed (https://www.youtube.com/feeds/videos.xml?channel_id=...). This needs NO
API key. Returned videos are later matched to story clusters by category + title
overlap so each brief can show a relevant clip.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

import httpx

logger = logging.getLogger("xyle.news.youtube")

_FEED = "https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"

# Normalize YouTube source categories to news cluster categories.
_CATEGORY_MAP = {
    "world_news": "world",
    "world": "world",
    "economy": "economy",
    "technology": "technology",
    "tech": "technology",
    "ai": "ai",
    "us": "us",
    "geopolitics": "geopolitics",
}


def normalize_category(category: str) -> str:
    return _CATEGORY_MAP.get((category or "").lower(), (category or "").lower())


def fetch_youtube_videos(channels: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Fetch recent videos for each enabled channel via its RSS feed."""
    try:
        import feedparser
    except ImportError:
        logger.warning("feedparser not installed — cannot fetch YouTube context")
        return []

    videos: list[dict[str, Any]] = []
    for channel in channels:
        if not channel.get("enabled", True):
            continue
        channel_id = channel.get("channel_id")
        if not channel_id:
            continue
        max_videos = int(channel.get("max_videos_per_run", 3))
        category = normalize_category(channel.get("category", ""))
        channel_name = channel.get("channel_name", "")
        url = _FEED.format(channel_id=channel_id)
        try:
            with httpx.Client(timeout=20, follow_redirects=True) as client:
                resp = client.get(url)
                resp.raise_for_status()
                parsed = feedparser.parse(resp.text)
        except Exception as exc:  # noqa: BLE001
            logger.warning("YouTube RSS failed for %s: %s", channel_name, exc)
            continue

        for entry in parsed.entries[:max_videos]:
            video_id = entry.get("yt_videoid") or _video_id_from_link(entry.get("link", ""))
            if not video_id:
                continue
            published = None
            if entry.get("published"):
                try:
                    published = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
                except Exception:  # noqa: BLE001
                    published = None
            thumb = None
            media_thumb = entry.get("media_thumbnail")
            if isinstance(media_thumb, list) and media_thumb:
                thumb = media_thumb[0].get("url")
            videos.append(
                {
                    "video_id": video_id,
                    "title": (entry.get("title") or "").strip(),
                    "url": entry.get("link") or f"https://www.youtube.com/watch?v={video_id}",
                    "embed_url": f"https://www.youtube.com/embed/{video_id}",
                    "thumbnail_url": thumb or f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
                    "channel_name": channel_name,
                    "category": category,
                    "published_at": published.isoformat() if published else None,
                }
            )
    return videos


def _video_id_from_link(link: str) -> str | None:
    import re

    match = re.search(r"[?&]v=([\w-]+)", link)
    return match.group(1) if match else None


# Backwards-compatible no-op alias used elsewhere.
def fetch_youtube_context(*_args, **_kwargs) -> list[dict[str, Any]]:
    return []
