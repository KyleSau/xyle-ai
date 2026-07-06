from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import settings
from app.news.sources.base import RawArticle

logger = logging.getLogger("xyle.news.reddit")


async def fetch_reddit_posts(subreddit: str, *, config: dict[str, Any]) -> list[RawArticle]:
    """Fetch hot posts from Reddit public JSON endpoint (read-only, no OAuth for MVP)."""
    if not config.get("enabled", True):
        return []
    sort = config.get("sort", "hot")
    limit = min(int(config.get("max_posts_per_run", 10)), 25)
    url = f"https://www.reddit.com/r/{subreddit}/{sort}.json?limit={limit}"
    headers = {"User-Agent": settings.reddit_user_agent}
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers=headers) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:
        logger.warning("Reddit fetch failed r/%s: %s", subreddit, exc)
        return []

    posts: list[RawArticle] = []
    min_score = int(config.get("min_score", 0))
    category = config.get("category", "social")
    for child in payload.get("data", {}).get("children", []):
        data = child.get("data", {})
        score = int(data.get("score") or 0)
        if score < min_score:
            continue
        title = (data.get("title") or "").strip()
        if not title:
            continue
        created = datetime.fromtimestamp(data.get("created_utc", 0), tz=timezone.utc)
        posts.append(
            RawArticle(
                title=title,
                url=f"https://www.reddit.com{data.get('permalink', '')}",
                summary=(data.get("selftext") or "")[:800],
                publisher=f"r/{subreddit}",
                category=category,
                published_at=created,
                source_name=f"reddit:{subreddit}",
                credibility_tier=2,
                raw_text=data.get("selftext") or "",
                image_url=_reddit_image(data),
            )
        )
    return posts


def _reddit_image(data: dict[str, Any]) -> str | None:
    """Extract a usable preview image from a Reddit post payload."""
    import html as _html

    preview = data.get("preview") or {}
    images = preview.get("images") or []
    if images:
        source = (images[0] or {}).get("source") or {}
        url = source.get("url")
        if url:
            return _html.unescape(url)
    # og:image-style fields on link posts.
    for key in ("url_overridden_by_dest", "url"):
        url = data.get(key)
        if url and url.lower().rsplit("?", 1)[0].endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")):
            return url
    thumb = data.get("thumbnail")
    if thumb and thumb.startswith("http"):
        return thumb
    return None
