from __future__ import annotations

import logging
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

from app.config import settings
from app.research.extractors.html import extract_html_text
from app.research.extractors.pdf import extract_pdf_text
from app.research.schema import SearchResult

logger = logging.getLogger("xyle.research.fetcher")

# Be conservative: short timeout, skip obvious non-content URLs.
SKIP_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".zip", ".exe", ".mp4", ".mp3", ".svg", ".webp"}
USER_AGENT = "XyleResearchBot/1.0 (+local research assistant; respectful fetch)"


class WebFetcher:
    def __init__(self, timeout: int | None = None) -> None:
        self.timeout = timeout or settings.research_fetch_timeout
        self.max_chars = settings.research_max_page_chars

    def should_skip_url(self, url: str) -> bool:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            return True
        path = parsed.path.lower()
        return any(path.endswith(ext) for ext in SKIP_EXTENSIONS)

    async def fetch(self, result: SearchResult) -> dict:
        """
        Fetch a search result and return extracted content metadata.
        Does not raise on failure — caller should handle partial results.
        """
        if self.should_skip_url(result.url):
            return {
                "ok": False,
                "error": "skipped_url",
                "title": result.title,
                "url": result.url,
                "raw_text": "",
                "cleaned_text": "",
                "publisher": result.source_name,
                "accessed_at": datetime.now(timezone.utc),
            }

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout,
                follow_redirects=True,
                headers={"User-Agent": USER_AGENT},
            ) as client:
                resp = await client.get(result.url)
                resp.raise_for_status()
                content_type = resp.headers.get("content-type", "").lower()
                raw = resp.text if "text" in content_type or "html" in content_type else resp.content[:500_000].decode("utf-8", errors="ignore")

            if result.url.lower().endswith(".pdf") or "pdf" in content_type:
                # For remote PDFs we'd need to save temp file; MVP skip unless mock URL
                cleaned = ""
            else:
                cleaned = extract_html_text(raw, result.url)

            if not cleaned and result.snippet:
                cleaned = result.snippet

            cleaned = cleaned[: self.max_chars]
            raw = raw[: self.max_chars]

            return {
                "ok": bool(cleaned.strip()),
                "error": None if cleaned.strip() else "empty_content",
                "title": result.title,
                "url": result.url,
                "raw_text": raw,
                "cleaned_text": cleaned,
                "publisher": result.source_name or urlparse(result.url).netloc,
                "published_at": result.published_at,
                "accessed_at": datetime.now(timezone.utc),
            }
        except Exception as exc:
            logger.warning("Fetch failed for %s: %s", result.url, exc)
            fallback = result.snippet or ""
            return {
                "ok": bool(fallback.strip()),
                "error": str(exc),
                "title": result.title,
                "url": result.url,
                "raw_text": fallback,
                "cleaned_text": fallback,
                "publisher": result.source_name or urlparse(result.url).netloc,
                "published_at": result.published_at,
                "accessed_at": datetime.now(timezone.utc),
            }


async def fetch_mock_page(result: SearchResult) -> dict:
    """Rich synthetic page content for mock search URLs."""
    body = (
        f"# {result.title}\n\n"
        f"{result.snippet}\n\n"
        f"This source discusses {result.title} in detail. "
        "It includes definitions, practical recommendations, limitations, and comparisons to alternatives. "
        "Primary evidence includes measurements, named tools, and step-by-step implementation guidance. "
        "Common mistakes include using base models instead of instruct models, ignoring stop sequences, "
        "and failing to validate citations against actual source text.\n\n"
        "## Key points\n"
        "- Prefer structured retrieval over ad-hoc copying\n"
        "- Validate claims against source excerpts\n"
        "- Document uncertainty when sources disagree\n"
    )
    return {
        "ok": True,
        "error": None,
        "title": result.title,
        "url": result.url,
        "raw_text": body,
        "cleaned_text": body,
        "publisher": result.source_name or "example.org",
        "published_at": result.published_at,
        "accessed_at": datetime.now(timezone.utc),
    }
