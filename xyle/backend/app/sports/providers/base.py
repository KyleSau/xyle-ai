"""Sports schedule provider abstraction.

Implementations resolve "who is playing today / fixtures / scores" style queries.
A provider may be a dedicated sports API (ESPN, API-Football, SportsDataIO) or a
real-web-search fallback. Mock/demo data is never returned as real.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class SportsEvent:
    name: str = ""
    competition: str = ""
    start_time: str | None = None
    status: str | None = None
    home: str | None = None
    away: str | None = None
    score: str | None = None


@dataclass
class SportsScheduleResult:
    ok: bool
    provider: str
    events: list[SportsEvent] = field(default_factory=list)
    # Real, validated sources backing the result (url/title/domain dicts).
    sources: list[dict[str, Any]] = field(default_factory=list)
    # Raw context text the model can ground on (already validated as real).
    context_text: str = ""
    error: str | None = None
    unavailable: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "provider": self.provider,
            "events": [asdict(e) for e in self.events],
            "sources": self.sources,
            "error": self.error,
            "unavailable": self.unavailable,
        }


# Official / high-trust domains preferred for sports schedules.
PREFERRED_SPORTS_DOMAINS = (
    "fifa.com",
    "espn.com",
    "foxsports.com",
    "bbc.com",
    "bbc.co.uk",
    "uefa.com",
    "nba.com",
    "nfl.com",
    "mlb.com",
    "premierleague.com",
    "olympics.com",
)


class SportsScheduleProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def get_schedule(self, query: str, *, queries: list[str] | None = None) -> SportsScheduleResult:
        raise NotImplementedError
