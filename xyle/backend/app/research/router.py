from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.research.engine import research_engine
from app.research.schema import (
    ResearchEventOut,
    ResearchReportOut,
    ResearchStartRequest,
    ResearchStartResponse,
    ResearchStatusOut,
)
from app.research.store import research_store

router = APIRouter(prefix="/api/research", tags=["research"])


def _plan_out(job_id: str):
    plan = research_store.get_plan(job_id)
    if not plan:
        return None
    return {
        "objective": plan.objective,
        "assumptions": plan.assumptions or [],
        "subquestions": plan.subquestions or [],
        "search_queries": plan.search_queries or [],
        "source_preferences": plan.source_preferences or {},
        "expected_output_format": plan.expected_output_format,
    }


@router.post("/start", response_model=ResearchStartResponse)
async def start_research(req: ResearchStartRequest):
    if not req.query.strip():
        raise HTTPException(400, "query is required")
    job = research_store.create_job(
        user_query=req.query.strip(),
        depth=req.depth,
        source_config=req.sources.model_dump(),
        source_preferences=req.sourcePreferences.model_dump(),
        conversation_id=req.conversation_id,
    )
    research_store.add_event(job.id, "plan_created", "Research job queued")
    await research_engine.start_job(
        job_id=job.id,
        query=req.query.strip(),
        depth=req.depth,
        source_config=req.sources.model_dump(),
        source_preferences=req.sourcePreferences.model_dump(),
    )
    return ResearchStartResponse(jobId=job.id, status="queued")


@router.get("/status/{job_id}", response_model=ResearchStatusOut)
def research_status(job_id: str):
    job = research_store.get_job(job_id)
    if not job:
        raise HTTPException(404, "Research job not found")
    return ResearchStatusOut(
        jobId=job.id,
        user_query=job.user_query,
        status=job.status,
        depth=job.depth,
        created_at=job.created_at,
        updated_at=job.updated_at,
        error_message=job.error_message,
        final_report_id=job.final_report_id,
        plan=_plan_out(job.id),
        stats=job.stats or {},
    )


@router.get("/events/{job_id}")
def research_events(job_id: str, after: str | None = None):
    job = research_store.get_job(job_id)
    if not job:
        raise HTTPException(404, "Research job not found")
    events = research_store.list_events(job_id, after_id=after)
    return [
        ResearchEventOut(
            id=e.id,
            job_id=e.job_id,
            timestamp=e.created_at,
            type=e.event_type,
            message=e.message,
            metadata=e.event_metadata or {},
        ).model_dump()
        for e in events
    ]


@router.get("/report/{job_id}", response_model=ResearchReportOut)
def research_report(job_id: str):
    job = research_store.get_job(job_id)
    if not job:
        raise HTTPException(404, "Research job not found")
    report = research_store.get_report(job_id)
    if not report:
        raise HTTPException(404, "Report not ready")
    citations = [
        {
            "citation_label": c.citation_label,
            "source_id": c.source_id,
            "note_id": c.note_id,
            "url": c.url,
            "title": c.title,
            "quote": c.quote,
        }
        for c in research_store.list_citations(job_id)
    ]
    return ResearchReportOut(
        jobId=job_id,
        report_id=report.id,
        markdown=report.markdown,
        sources_used=report.sources_used or [],
        citations=citations,
        created_at=report.created_at,
        debug=report.debug or {},
    )


@router.get("/sources/{job_id}")
def research_sources(job_id: str):
    job = research_store.get_job(job_id)
    if not job:
        raise HTTPException(404, "Research job not found")
    sources = research_store.list_sources(job_id)
    notes = research_store.list_notes(job_id)
    return {
        "sources": [
            {
                "id": s.id,
                "label": s.label,
                "title": s.title,
                "url": s.url,
                "publisher": s.publisher,
                "source_type": s.source_type,
                "relevance_score": s.relevance_score,
                "fetch_error": s.fetch_error,
            }
            for s in sources
        ],
        "notes": [
            {
                "id": n.id,
                "source_id": n.source_id,
                "claim": n.claim,
                "summary": n.summary,
                "quote": n.quote,
                "confidence": n.confidence,
                "relevance_score": n.relevance_score,
            }
            for n in notes
        ],
    }


@router.post("/cancel/{job_id}")
def cancel_research(job_id: str):
    ok = research_engine.cancel_job(job_id)
    if not ok:
        job = research_store.get_job(job_id)
        if not job:
            raise HTTPException(404, "Research job not found")
        raise HTTPException(400, f"Cannot cancel job in status '{job.status}'")
    return {"ok": True, "jobId": job_id, "status": "cancelled"}


@router.get("/stream/{job_id}")
async def research_stream(job_id: str):
    job = research_store.get_job(job_id)
    if not job:
        raise HTTPException(404, "Research job not found")

    import asyncio
    import json

    async def event_stream():
        last_id = None
        while True:
            events = research_store.list_events(job_id, after_id=last_id)
            for event in events:
                last_id = event.id
                payload = {
                    "id": event.id,
                    "job_id": event.job_id,
                    "timestamp": event.created_at.isoformat(),
                    "type": event.event_type,
                    "message": event.message,
                    "metadata": event.event_metadata or {},
                }
                yield f"data: {json.dumps(payload)}\n\n"
            current = research_store.get_job(job_id)
            if current and current.status in {"complete", "failed", "cancelled"}:
                yield f"data: {json.dumps({'type': 'done', 'status': current.status, 'job_id': job_id})}\n\n"
                break
            await asyncio.sleep(1.5)

    return StreamingResponse(event_stream(), media_type="text/event-stream")
