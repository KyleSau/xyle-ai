from __future__ import annotations

from dataclasses import dataclass, field

from app.verification.evidence_extractor import generate_search_queries
from app.web_search.service import run_bounded_web_search


@dataclass
class ClaimSearchResult:
    queries: list[str] = field(default_factory=list)
    results: list[dict] = field(default_factory=list)


@dataclass
class _Hit:
    url: str
    title: str
    snippet: str


class _SearchBundle:
    def __init__(self, queries: list[str], results: list[_Hit]):
        self.queries = queries
        self.results = results


async def search_for_claim(claim: str, *, context: str = "") -> _SearchBundle:
    queries = generate_search_queries(claim, context)
    if not queries:
        return _SearchBundle([], [])

    query = queries[0]
    try:
        pack = await run_bounded_web_search(query)
    except Exception:
        return _SearchBundle(queries, [])

    hits = [
        _Hit(url=r.url, title=r.title, snippet=r.snippet or "")
        for r in pack.results
        if r.url
    ]
    return _SearchBundle(queries, hits)
