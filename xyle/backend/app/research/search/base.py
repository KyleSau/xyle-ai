from __future__ import annotations

from abc import ABC, abstractmethod

from app.research.schema import SearchResult


class SearchProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        raise NotImplementedError
