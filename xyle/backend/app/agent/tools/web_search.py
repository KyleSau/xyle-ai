from __future__ import annotations

from app.web_search.service import run_bounded_web_search


async def tool_web_search(args: dict, ctx: dict):
    query = str(args.get("query", "")).strip()
    if not query:
        raise ValueError("query is required")
    evidence = await run_bounded_web_search(query)
    ctx.setdefault("notes", []).append(evidence.evidence_pack[:4000])
    return {
        "query": query,
        "queries_used": evidence.queries_used,
        "results": [r.model_dump() for r in evidence.results],
        "pages_read": len(evidence.pages_read),
        "provider": evidence.provider,
    }
