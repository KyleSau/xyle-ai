from __future__ import annotations

import httpx

from app.config import settings
from app.research.schema import SearchResult
from app.research.search.base import SearchProvider


class SearxngSearchProvider(SearchProvider):
    """Local-first search via a self-hosted SearxNG instance."""

    name = "searxng"

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or settings.searxng_url).rstrip("/")

    async def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        params = {"q": query, "format": "json", "language": "en"}
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(f"{self.base_url}/search", params=params)
            resp.raise_for_status()
            data = resp.json()

        results: list[SearchResult] = []
        for item in data.get("results", [])[:max_results]:
            results.append(
                SearchResult(
                    title=item.get("title") or item.get("url") or "Untitled",
                    url=item.get("url") or "",
                    snippet=item.get("content") or item.get("snippet") or "",
                    published_at=item.get("publishedDate"),
                    source_name=item.get("engine"),
                )
            )
        return [r for r in results if r.url]
