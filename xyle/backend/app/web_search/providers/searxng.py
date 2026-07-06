from __future__ import annotations

import httpx

from app.config import settings
from app.web_search.providers.base import WebSearchProvider
from app.web_search.schema import SearchResult


class SearxngWebSearchProvider(WebSearchProvider):
    name = "searxng"

    async def search(self, query: str, max_results: int = 8) -> list[SearchResult]:
        params = {"q": query, "format": "json", "language": "en"}
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(f"{settings.searxng_url.rstrip('/')}/search", params=params)
            resp.raise_for_status()
            data = resp.json()
        results: list[SearchResult] = []
        for idx, item in enumerate(data.get("results", [])[:max_results], start=1):
            url = item.get("url") or ""
            if not url:
                continue
            results.append(
                SearchResult(
                    id=f"S{idx}",
                    title=item.get("title") or url,
                    url=url,
                    snippet=item.get("content") or item.get("snippet") or "",
                    sourceName=item.get("engine"),
                    publishedAt=item.get("publishedDate"),
                )
            )
        return results
