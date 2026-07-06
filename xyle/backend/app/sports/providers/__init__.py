from __future__ import annotations

from app.config import settings
from app.sports.providers.base import SportsScheduleProvider
from app.sports.providers.web_fallback import WebFallbackSportsProvider


def get_sports_provider(name: str | None = None) -> SportsScheduleProvider:
    """Return the configured sports schedule provider.

    Future real providers (ESPN, API-Football, SportsDataIO) register here.
    """
    provider = (name or settings.sports_provider or "web_fallback").lower()
    # if provider == "espn": return EspnSportsProvider()
    # if provider == "api_football": return ApiFootballProvider()
    return WebFallbackSportsProvider()


def has_dedicated_sports_provider() -> bool:
    """True if a real sports API (not the web fallback) is configured."""
    return (settings.sports_provider or "web_fallback").lower() not in {"web_fallback", "", "base"}
