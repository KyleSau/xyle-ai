from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.config import settings
from app.web_search.fetcher import WebFetcher
from app.web_search.providers import get_web_search_provider
from app.web_search.schema import WebReadRequest, WebReadResponse, WebSearchRequest, WebSearchResponse
from app.web_search.service import run_bounded_web_search

router = APIRouter(prefix="/api/web", tags=["web-search"])


@router.post("/search", response_model=WebSearchResponse)
async def web_search(req: WebSearchRequest):
    if not settings.web_search_enabled:
        raise HTTPException(503, "Web search is disabled")
    if not req.query.strip():
        raise HTTPException(400, "query is required")
    provider = get_web_search_provider()
    max_results = min(req.maxResults, settings.web_max_results)
    results = await provider.search(req.query.strip(), max_results=max_results)
    return WebSearchResponse(query=req.query.strip(), results=results)


@router.post("/read", response_model=WebReadResponse)
async def web_read(req: WebReadRequest):
    if not settings.web_search_enabled:
        raise HTTPException(503, "Web search is disabled")
    if not req.url.strip():
        raise HTTPException(400, "url is required")
    fetcher = WebFetcher()
    return await fetcher.read_url(req.url.strip())


@router.post("/search-and-read")
async def web_search_and_read(req: WebSearchRequest):
    """Convenience endpoint used by tests and tooling."""
    if not settings.web_search_enabled:
        raise HTTPException(503, "Web search is disabled")
    evidence = await run_bounded_web_search(req.query.strip())
    return evidence.model_dump()
