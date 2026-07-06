from __future__ import annotations

from abc import ABC, abstractmethod

from app.web_search.schema import SearchResult


class WebSearchProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def search(self, query: str, max_results: int = 8) -> list[SearchResult]:
        raise NotImplementedError
