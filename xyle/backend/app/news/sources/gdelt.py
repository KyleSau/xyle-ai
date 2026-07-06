from __future__ import annotations

"""Placeholder adapters — configure API keys to enable."""

from app.news.sources.base import RawArticle


def fetch_gdelt(*args, **kwargs) -> list[RawArticle]:
    return []


def fetch_newsapi(*args, **kwargs) -> list[RawArticle]:
    return []


def fetch_youtube_context(*args, **kwargs) -> list[RawArticle]:
    return []
