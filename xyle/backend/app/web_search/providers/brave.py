from __future__ import annotations

import httpx

from app.config import settings
from app.web_search.providers.base import WebSearchProvider
from app.web_search.schema import SearchResult


class BraveWebSearchProvider(WebSearchProvider):
    name = "brave"

    async def search(self, query: str, max_results: int = 8) -> list[SearchResult]:
        if not settings.brave_search_api_key:
            raise RuntimeError("BRAVE_SEARCH_API_KEY is not configured")
        headers = {"Accept": "application/json", "X-Subscription-Token": settings.brave_search_api_key}
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(
                "https://api.search.brave.com/res/v1/web/search",
                headers=headers,
                params={"q": query, "count": max_results},
            )
            resp.raise_for_status()
            data = resp.json()
        results: list[SearchResult] = []
        for idx, item in enumerate(data.get("web", {}).get("results", [])[:max_results], start=1):
            results.append(
                SearchResult(
                    id=f"S{idx}",
                    title=item.get("title") or "Untitled",
                    url=item.get("url") or "",
                    snippet=item.get("description") or "",
                    sourceName="brave",
                    publishedAt=item.get("page_age"),
                )
            )
        return [r for r in results if r.url]
