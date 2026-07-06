from __future__ import annotations

from app.research.schema import SearchResult
from app.research.search.base import SearchProvider


class MockSearchProvider(SearchProvider):
    """Deterministic search results for offline/dev testing."""

    name = "mock"

    async def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        slug = query.lower().replace(" ", "-")[:40]
        templates = [
            (
                f"Overview: {query}",
                f"https://example.org/research/{slug}/overview",
                f"A practical overview of {query} with definitions, tradeoffs, and implementation notes.",
            ),
            (
                f"Primary source guide — {query}",
                f"https://docs.example.org/{slug}",
                f"Official-style documentation covering {query}, limitations, and recommended practices.",
            ),
            (
                f"Comparison and benchmarks — {query}",
                f"https://research.example.org/{slug}/comparison",
                f"Comparative analysis of approaches related to {query}, including hardware and quality tradeoffs.",
            ),
            (
                f"Recent developments — {query}",
                f"https://news.example.org/{slug}/2025",
                f"Recent updates and community findings about {query}.",
            ),
            (
                f"Troubleshooting {query}",
                f"https://wiki.example.org/{slug}/troubleshooting",
                f"Common pitfalls, debugging steps, and practical fixes for {query}.",
            ),
        ]
        results: list[SearchResult] = []
        for title, url, snippet in templates[:max_results]:
            results.append(SearchResult(title=title, url=url, snippet=snippet, source_name="mock"))
        return results
