"""Web-search fallback sports provider.

Runs real web search with official-source-preferred queries. If the only
configured search provider is mock (or search yields no valid sources), it
returns an *unavailable* result rather than fabricating fixtures.
"""

from __future__ import annotations

import logging

from app.config import settings
from app.sports.providers.base import (
    PREFERRED_SPORTS_DOMAINS,
    SportsScheduleProvider,
    SportsScheduleResult,
)
from app.web.source_validation import mock_search_allowed, validate_source

logger = logging.getLogger("xyle.sports.web_fallback")


def _domain(url: str) -> str:
    from urllib.parse import urlparse

    try:
        netloc = urlparse(url).netloc.lower()
        return netloc[4:] if netloc.startswith("www.") else netloc
    except Exception:
        return ""


def _rank(url: str) -> int:
    dom = _domain(url)
    for i, preferred in enumerate(PREFERRED_SPORTS_DOMAINS):
        if dom.endswith(preferred):
            return i
    return len(PREFERRED_SPORTS_DOMAINS) + 1


class WebFallbackSportsProvider(SportsScheduleProvider):
    name = "web_fallback"

    async def get_schedule(self, query: str, *, queries: list[str] | None = None) -> SportsScheduleResult:
        if not settings.web_search_enabled:
            return SportsScheduleResult(ok=False, provider=self.name, unavailable=True, error="web search disabled")

        from app.web_search.fetcher import WebFetcher
        from app.web_search.providers import get_web_search_provider
        from app.web_search.schema import SearchResult

        provider = get_web_search_provider()
        # Mock provider: never fabricate fixtures.
        if provider.name in {"mock", "demo", "fake"} and not mock_search_allowed():
            return SportsScheduleResult(
                ok=False, provider=self.name, unavailable=True,
                error="no real search provider configured (mock active)",
            )

        search_queries = (queries or [query])[:4]
        fetcher = WebFetcher()
        seen: dict[str, SearchResult] = {}
        idx = 1
        for q in search_queries:
            try:
                batch = await provider.search(q, max_results=settings.web_max_results)
            except Exception as exc:  # pragma: no cover - network
                logger.warning("sports search failed for %s: %s", q, exc)
                continue
            for item in batch:
                if item.url in seen:
                    continue
                seen[item.url] = SearchResult(
                    id=f"S{idx}", title=item.title, url=item.url,
                    snippet=item.snippet, sourceName=item.sourceName, publishedAt=item.publishedAt,
                )
                idx += 1

        ranked = sorted(seen.values(), key=lambda r: _rank(r.url))
        valid_sources: list[dict] = []
        context_parts: list[str] = []
        for result in ranked[: settings.web_max_pages_to_read]:
            page = await fetcher.read_search_result(result)
            text = page.get("cleanedText") or ""
            check = validate_source(
                {
                    "url": result.url,
                    "title": page.get("title") or result.title,
                    "snippet": result.snippet,
                    "cleanedText": text,
                    "fetchStatus": "success" if text else "error",
                    "provider": provider.name,
                    "sourceName": result.sourceName,
                    "query": query,
                    "metadata": page.get("metadata") or {},
                }
            )
            if not check.valid:
                continue
            valid_sources.append(
                {"url": result.url, "title": page.get("title") or result.title, "domain": _domain(result.url)}
            )
            context_parts.append(f"[{result.id}] {page.get('title') or result.title} ({result.url})\n{text[:2000]}")

        if not valid_sources:
            return SportsScheduleResult(
                ok=False, provider=self.name, unavailable=True,
                error="no valid sources retrieved",
            )

        return SportsScheduleResult(
            ok=True,
            provider=self.name,
            sources=valid_sources,
            context_text="\n\n".join(context_parts),
        )
