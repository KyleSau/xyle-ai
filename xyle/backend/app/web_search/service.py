from __future__ import annotations

from app.config import settings
from app.web_search.citations import build_evidence_pack
from app.web_search.decision import generate_search_queries
from app.web_search.fetcher import WebFetcher
from app.web_search.providers import get_web_search_provider
from app.web_search.schema import SearchResult, WebSearchEvidence


async def run_bounded_web_search(user_message: str) -> WebSearchEvidence:
    provider = get_web_search_provider()
    fetcher = WebFetcher()
    queries = generate_search_queries(user_message, max_queries=3)

    merged: dict[str, SearchResult] = {}
    fetch_errors: list[str] = []
    idx = 1

    for query in queries:
        try:
            batch = await provider.search(query, max_results=settings.web_max_results)
        except Exception as exc:
            fetch_errors.append(f"search:{query}:{exc}")
            continue
        for item in batch:
            if item.url in merged:
                continue
            merged[item.url] = SearchResult(
                id=f"S{idx}",
                title=item.title,
                url=item.url,
                snippet=item.snippet,
                sourceName=item.sourceName,
                publishedAt=item.publishedAt,
            )
            idx += 1

    results = list(merged.values())[: settings.web_max_results]
    pages_read: list[dict] = []
    for result in results[: settings.web_max_pages_to_read]:
        page = await fetcher.read_search_result(result)
        if page.get("error") and not page.get("cleanedText"):
            fetch_errors.append(f"read:{result.url}:{page['error']}")
        pages_read.append(page)

    evidence_pack = build_evidence_pack(results, pages_read)
    return WebSearchEvidence(
        query=user_message,
        queries_used=queries,
        results=results,
        pages_read=pages_read,
        evidence_pack=evidence_pack,
        provider=provider.name,
        fetch_errors=fetch_errors,
    )
