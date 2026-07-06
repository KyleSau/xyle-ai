from __future__ import annotations

import logging
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

from app.config import settings
from app.web_search.extractor import extract_readable_text, make_excerpt
from app.web_search.schema import SearchResult, WebReadResponse

logger = logging.getLogger("xyle.web_search.fetcher")

SKIP_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".zip", ".exe", ".mp4", ".mp3", ".svg", ".webp"}
USER_AGENT = "XyleWebSearchBot/1.0 (+local assistant; respectful fetch)"


class WebFetcher:
    def __init__(self) -> None:
        self.timeout = settings.web_fetch_timeout_seconds
        self.max_chars = settings.research_max_page_chars

    def should_skip(self, url: str) -> bool:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            return True
        return any(parsed.path.lower().endswith(ext) for ext in SKIP_EXTENSIONS)

    async def read_url(self, url: str) -> WebReadResponse:
        if self.should_skip(url):
            return WebReadResponse(url=url, cleanedText="", excerpt="", metadata={"error": "skipped_url"})

        if "example.org" in url:
            body = (
                f"Mock page content for {url}. This page contains current factual information, "
                "release notes, comparisons, and practical guidance suitable for citation in answers."
            )
            return WebReadResponse(
                url=url,
                title=url.split("/")[-1].replace("-", " ").title(),
                cleanedText=body,
                excerpt=make_excerpt(body),
                metadata={"mock": True, "accessed_at": datetime.now(timezone.utc).isoformat()},
            )

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout,
                follow_redirects=True,
                headers={"User-Agent": USER_AGENT},
            ) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                content_type = resp.headers.get("content-type", "").lower()
                raw = resp.text if "text" in content_type or "html" in content_type else resp.content[:500_000].decode("utf-8", errors="ignore")
            cleaned = extract_readable_text(raw, url)[: self.max_chars]
            title = urlparse(url).netloc
            if not cleaned:
                cleaned = raw[:2000]
            return WebReadResponse(
                url=url,
                title=title,
                cleanedText=cleaned,
                excerpt=make_excerpt(cleaned),
                metadata={"accessed_at": datetime.now(timezone.utc).isoformat(), "content_type": content_type},
            )
        except Exception as exc:
            logger.warning("Failed to fetch %s: %s", url, exc)
            return WebReadResponse(url=url, cleanedText="", excerpt="", metadata={"error": str(exc)})

    async def read_search_result(self, result: SearchResult) -> dict:
        page = await self.read_url(result.url)
        return {
            "id": result.id,
            "url": result.url,
            "title": page.title or result.title,
            "snippet": result.snippet,
            "sourceName": result.sourceName,
            "cleanedText": page.cleanedText,
            "excerpt": page.excerpt or result.snippet,
            "metadata": page.metadata,
            "error": page.metadata.get("error"),
        }
