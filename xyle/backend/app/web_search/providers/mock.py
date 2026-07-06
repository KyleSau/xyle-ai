from __future__ import annotations

from app.web_search.providers.base import WebSearchProvider
from app.web_search.schema import SearchResult


class MockWebSearchProvider(WebSearchProvider):
    name = "mock"

    async def search(self, query: str, max_results: int = 8) -> list[SearchResult]:
        slug = query.lower().replace(" ", "-")[:40]
        rows = [
            (f"{query} — overview", f"https://example.org/web/{slug}/overview", f"Overview and current info about {query}."),
            (f"{query} — docs", f"https://docs.example.org/{slug}", f"Documentation and release notes for {query}."),
            (f"{query} — news", f"https://news.example.org/{slug}/latest", f"Recent news and updates on {query}."),
            (f"{query} — comparison", f"https://wiki.example.org/{slug}", f"Comparison and practical guidance for {query}."),
        ]
        results: list[SearchResult] = []
        for idx, (title, url, snippet) in enumerate(rows[:max_results], start=1):
            results.append(
                SearchResult(
                    id=f"S{idx}",
                    title=title,
                    url=url,
                    snippet=snippet,
                    sourceName="mock",
                )
            )
        return results
