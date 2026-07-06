from __future__ import annotations

import logging
from typing import Any

import httpx

logger = logging.getLogger("xyle.video.youtube")


async def fetch_video_metadata(video_id: str) -> dict[str, Any]:
    url = f"https://www.youtube.com/watch?v={video_id}"
    oembed_url = "https://www.youtube.com/oembed"
    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        resp = await client.get(oembed_url, params={"url": url, "format": "json"})
        resp.raise_for_status()
        data = resp.json()
    return {
        "youtube_video_id": video_id,
        "url": url,
        "title": data.get("title") or video_id,
        "channel_name": data.get("author_name"),
        "thumbnail_url": data.get("thumbnail_url"),
        "embed_url": f"https://www.youtube.com/embed/{video_id}",
        "description": None,
        "view_count": None,
        "like_count": None,
        "comment_count": None,
    }


async def fetch_video_metadata_api(video_id: str, api_key: str) -> dict[str, Any]:
    if not api_key:
        return await fetch_video_metadata(video_id)
    url = "https://www.googleapis.com/youtube/v3/videos"
    params = {"part": "snippet,statistics,contentDetails", "id": video_id, "key": api_key}
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        items = resp.json().get("items") or []
    if not items:
        return await fetch_video_metadata(video_id)
    item = items[0]
    snippet = item.get("snippet", {})
    stats = item.get("statistics", {})
    return {
        "youtube_video_id": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "title": snippet.get("title") or video_id,
        "description": snippet.get("description"),
        "channel_id": snippet.get("channelId"),
        "channel_name": snippet.get("channelTitle"),
        "published_at": snippet.get("publishedAt"),
        "thumbnail_url": (snippet.get("thumbnails") or {}).get("high", {}).get("url"),
        "view_count": int(stats.get("viewCount") or 0) if stats.get("viewCount") else None,
        "like_count": int(stats.get("likeCount") or 0) if stats.get("likeCount") else None,
        "comment_count": int(stats.get("commentCount") or 0) if stats.get("commentCount") else None,
        "embed_url": f"https://www.youtube.com/embed/{video_id}",
        "tags": snippet.get("tags") or [],
    }
