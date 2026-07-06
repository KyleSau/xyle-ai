from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from app.news.sources.base import RawArticle

logger = logging.getLogger("xyle.news.rss")

_IMG_SRC = re.compile(r"<img[^>]+src=[\"']([^\"']+)[\"']", re.I)


def fetch_rss_feed(url: str, *, source_name: str, category: str, credibility_tier: int) -> list[RawArticle]:
    try:
        import feedparser
    except ImportError:
        logger.warning("feedparser not installed — pip install feedparser")
        return []

    try:
        with httpx.Client(timeout=20, follow_redirects=True) as client:
            resp = client.get(url)
            resp.raise_for_status()
            parsed = feedparser.parse(resp.text)
    except Exception as exc:
        logger.warning("RSS fetch failed for %s: %s", url, exc)
        return []

    articles: list[RawArticle] = []
    for entry in parsed.entries[:40]:
        title = (entry.get("title") or "").strip()
        link = (entry.get("link") or "").strip()
        if not title or not link:
            continue
        summary = (entry.get("summary") or entry.get("description") or "")[:1200]
        published = None
        if entry.get("published"):
            try:
                published = parsedate_to_datetime(entry["published"])
                if published.tzinfo is None:
                    published = published.replace(tzinfo=timezone.utc)
            except Exception:
                published = None
        articles.append(
            RawArticle(
                title=title,
                url=link,
                summary=_strip_html(summary),
                publisher=source_name,
                category=category,
                published_at=published,
                source_name=source_name,
                credibility_tier=credibility_tier,
                raw_text=summary,
                image_url=_extract_image(entry),
            )
        )
    return articles


def _extract_image(entry: Any) -> str | None:
    """Pull a representative image from common RSS image conventions.

    Feeds frequently advertise the same image at several sizes (BBC, NPR, AP
    ship a tiny thumbnail first). Picking the first one yields a low-res image
    that looks blurry once it's stretched into a hero, so we prefer the widest
    candidate and upgrade known CDN thumbnails to a larger size.
    """
    # media:content / media:thumbnail (Reuters, AP, BBC, NPR, etc.)
    candidates: list[tuple[int, str]] = []
    for key in ("media_content", "media_thumbnail"):
        media = entry.get(key)
        if isinstance(media, list):
            for m in media:
                url = (m or {}).get("url")
                if url:
                    candidates.append((_coerce_int((m or {}).get("width")), url))
    if candidates:
        # max() keeps the first entry on ties, preserving feed order when no
        # width metadata is present.
        best = max(candidates, key=lambda c: c[0])
        return _upgrade_image_url(best[1])

    # Enclosures (image/* type or image-looking extension).
    for enc in entry.get("enclosures", []) or []:
        url = (enc or {}).get("href") or (enc or {}).get("url")
        etype = (enc or {}).get("type", "")
        if url and (etype.startswith("image/") or _looks_like_image(url)):
            return _upgrade_image_url(url)
    for link in entry.get("links", []) or []:
        if (link or {}).get("rel") == "enclosure":
            url = (link or {}).get("href")
            if url and ((link.get("type", "").startswith("image/")) or _looks_like_image(url)):
                return _upgrade_image_url(url)

    # First <img> inside content/summary HTML.
    html_blobs: list[str] = []
    for content in entry.get("content", []) or []:
        if isinstance(content, dict) and content.get("value"):
            html_blobs.append(content["value"])
    html_blobs.append(entry.get("summary") or entry.get("description") or "")
    for blob in html_blobs:
        match = _IMG_SRC.search(blob)
        if match:
            return _upgrade_image_url(match.group(1))
    return None


def _coerce_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


# Minimum width we ask CDNs for when upgrading a thumbnail to hero size.
_TARGET_WIDTH = 800


def _upgrade_image_url(url: str) -> str:
    """Bump known low-res CDN thumbnails up to a hero-sized variant."""
    if not url:
        return url

    # BBC ichef: .../news/240/cpsprodpb/... -> widen the size segment.
    if "ichef.bbci.co.uk" in url:
        url = re.sub(
            r"(ichef\.bbci\.co\.uk/[\w./-]*?/)(\d{2,4})(/)",
            lambda m: f"{m.group(1)}{_TARGET_WIDTH}{m.group(3)}",
            url,
            count=1,
        )
        return url

    # NPR media: image-s400-c85.jpg -> larger -s#### crop variant.
    if "media.npr.org" in url:
        url = re.sub(r"-s(\d{2,4})-", f"-s{_TARGET_WIDTH}-", url, count=1)
        return url

    # Generic ?width=/?w= thumbnails (Guardian, WordPress, etc.).
    def _bump(match: "re.Match[str]") -> str:
        try:
            current = int(match.group(2))
        except ValueError:
            return match.group(0)
        if current >= _TARGET_WIDTH:
            return match.group(0)
        return f"{match.group(1)}{_TARGET_WIDTH}"

    url = re.sub(r"([?&](?:width|w)=)(\d{2,4})", _bump, url, count=1)
    return url


def _looks_like_image(url: str) -> bool:
    return bool(re.search(r"\.(?:jpg|jpeg|png|webp|gif|avif)(?:\?|$)", url, re.I))


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text).strip()
