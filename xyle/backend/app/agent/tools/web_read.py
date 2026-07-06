from __future__ import annotations

from app.web_search.fetcher import WebFetcher


async def tool_web_read(args: dict, ctx: dict):
    url = str(args.get("url", "")).strip()
    if not url:
        raise ValueError("url is required")
    page = await WebFetcher().read_url(url)
    ctx.setdefault("observations", []).append(page.excerpt or page.cleanedText[:1000])
    return page.model_dump()
