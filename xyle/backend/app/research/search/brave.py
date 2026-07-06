from __future__ import annotations

import httpx

from app.config import settings
from app.research.schema import SearchResult
from app.research.search.base import SearchProvider


class BraveSearchProvider(SearchProvider):
    name = "brave"

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key or settings.brave_search_api_key

    async def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        if not self.api_key:
            raise RuntimeError("BRAVE_SEARCH_API_KEY / XYLE_BRAVE_SEARCH_API_KEY is not configured")

        headers = {"Accept": "application/json", "X-Subscription-Token": self.api_key}
        params = {"q": query, "count": max_results}
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(
                "https://api.search.brave.com/res/v1/web/search",
                headers=headers,
                params=params,
            )
            resp.raise_for_status()
            data = resp.json()

        results: list[SearchResult] = []
        web = data.get("web", {})
        for item in web.get("results", [])[:max_results]:
            results.append(
                SearchResult(
                    title=item.get("title") or "Untitled",
                    url=item.get("url") or "",
                    snippet=item.get("description") or "",
                    published_at=item.get("page_age"),
                    source_name="brave",
                )
            )
        return results
