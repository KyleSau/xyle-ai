from __future__ import annotations

import logging
from typing import Any

from app.config import settings
from app.video.store import VideoStore, hash_author

logger = logging.getLogger("xyle.video.comments")


async def fetch_top_comments(video_id: str, *, video_db_id: str, store: VideoStore | None = None) -> dict[str, Any]:
    store = store or VideoStore()
    max_comments = settings.video_max_comments_mvp
    api_key = settings.youtube_api_key
    if not api_key:
        logger.info("YouTube API key not configured — comment fetch skipped for %s", video_id)
        return {
            "fetched": 0,
            "mode": "unavailable",
            "total_reported": None,
            "includes_replies": False,
            "sampled": True,
            "note": "Configure XYLE_YOUTUBE_API_KEY to fetch real comments.",
        }

    url = "https://www.googleapis.com/youtube/v3/commentThreads"
    params = {
        "part": "snippet",
        "videoId": video_id,
        "maxResults": min(100, max_comments),
        "order": "relevance",
        "textFormat": "plainText",
        "key": api_key,
    }
    import httpx

    fetched = 0
    total_reported = None
    async with httpx.AsyncClient(timeout=20) as client:
        while fetched < max_comments:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            payload = resp.json()
            total_reported = payload.get("pageInfo", {}).get("totalResults")
            for item in payload.get("items", []):
                snippet = item["snippet"]["topLevelComment"]["snippet"]
                comment_id = item["snippet"]["topLevelComment"]["id"]
                store.save_comment(
                    {
                        "video_id": video_db_id,
                        "youtube_comment_id": comment_id,
                        "text": snippet.get("textDisplay") or "",
                        "like_count": int(snippet.get("likeCount") or 0),
                        "published_at": snippet.get("publishedAt"),
                        "author_display_name_hash": hash_author(snippet.get("authorDisplayName") or ""),
                        "is_reply": False,
                        "raw_json": {"authorHidden": True},
                    }
                )
                fetched += 1
            token = payload.get("nextPageToken")
            if not token or fetched >= max_comments:
                break
            params["pageToken"] = token

    return {
        "fetched": fetched,
        "mode": "relevance",
        "total_reported": total_reported,
        "includes_replies": False,
        "sampled": fetched < (total_reported or fetched),
    }
