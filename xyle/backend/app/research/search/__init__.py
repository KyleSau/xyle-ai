from __future__ import annotations

from app.config import settings
from app.research.search.base import SearchProvider
from app.research.search.brave import BraveSearchProvider
from app.research.search.mock import MockSearchProvider
from app.research.search.searxng import SearxngSearchProvider


def get_search_provider(name: str | None = None) -> SearchProvider:
    provider = (name or settings.search_provider).lower()
    if provider == "searxng":
        return SearxngSearchProvider()
    if provider == "brave":
        return BraveSearchProvider()
    return MockSearchProvider()
