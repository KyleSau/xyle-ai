from __future__ import annotations

from app.config import settings
from app.web_search.providers.base import WebSearchProvider
from app.web_search.providers.brave import BraveWebSearchProvider
from app.web_search.providers.mock import MockWebSearchProvider
from app.web_search.providers.searxng import SearxngWebSearchProvider


def get_web_search_provider(name: str | None = None) -> WebSearchProvider:
    provider = (name or settings.web_search_provider).lower()
    if provider == "searxng":
        return SearxngWebSearchProvider()
    if provider == "brave":
        return BraveWebSearchProvider()
    return MockWebSearchProvider()
