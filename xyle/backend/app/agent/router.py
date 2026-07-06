from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.agent.loop import agent_loop
from app.agent.schema import AgentApprovalRequest, AgentEventOut, AgentStartRequest, AgentStartResponse, AgentStatusOut
from app.agent.state import agent_store
from app.config import settings

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/start", response_model=AgentStartResponse)
async def start_agent(req: AgentStartRequest):
    if not settings.agent_enabled:
        raise HTTPException(503, "Agent mode is disabled")
    if not req.goal.strip():
        raise HTTPException(400, "goal is required")
    if req.permission_mode == "danger_full_access" and not settings.debug:
        raise HTTPException(403, "danger_full_access requires debug mode")
    job = agent_store.create_job(
        goal=req.goal.strip(),
        permission_mode=req.permission_mode,
        max_steps=min(req.max_steps, 30),
        conversation_id=req.conversation_id,
    )
    agent_store.add_event(job.id, "thought_summary", "Agent job queued")
    await agent_loop.start(job.id)
    return AgentStartResponse(jobId=job.id, status="queued")


@router.get("/status/{job_id}", response_model=AgentStatusOut)
def agent_status(job_id: str):
    job = agent_store.get_job(job_id)
    if not job:
        raise HTTPException(404, "Agent job not found")
    pending = agent_store.pending_approval(job_id)
    pending_payload = None
    if pending:
        pending_payload = {
            "id": pending.id,
            "tool": pending.tool_name,
            "summary": pending.action_summary,
            "payload": pending.payload,
        }
    return AgentStatusOut(
        jobId=job.id,
        user_goal=job.user_goal,
        status=job.status,
        permission_mode=job.permission_mode,
        max_steps=job.max_steps,
        step_count=job.step_count,
        created_at=job.created_at,
        updated_at=job.updated_at,
        result_summary=job.result_summary,
        error_message=job.error_message,
        pending_approval=pending_payload,
        metadata=job.job_metadata or {},
    )


@router.get("/events/{job_id}")
def agent_events(job_id: str, after: str | None = None):
    job = agent_store.get_job(job_id)
    if not job:
        raise HTTPException(404, "Agent job not found")
    events = agent_store.list_events(job_id, after_id=after)
    return [
        AgentEventOut(
            id=e.id,
            job_id=e.job_id,
            timestamp=e.created_at,
            type=e.event_type,
            message=e.message,
            metadata=e.event_metadata or {},
        ).model_dump()
        for e in events
    ]


@router.post("/approve/{job_id}/{approval_id}")
async def approve_agent(job_id: str, approval_id: str, req: AgentApprovalRequest):
    job = agent_store.get_job(job_id)
    if not job:
        raise HTTPException(404, "Agent job not found")
    await agent_loop.resume_after_approval(job_id, approval_id, req.approved, req.edited_instruction)
    return {"ok": True, "approved": req.approved}


@router.post("/cancel/{job_id}")
def cancel_agent(job_id: str):
    ok = agent_loop.cancel(job_id)
    if not ok:
        job = agent_store.get_job(job_id)
        if not job:
            raise HTTPException(404, "Agent job not found")
        raise HTTPException(400, f"Cannot cancel job in status '{job.status}'")
    return {"ok": True, "jobId": job_id, "status": "cancelled"}


@router.get("/stream/{job_id}")
async def agent_stream(job_id: str):
    job = agent_store.get_job(job_id)
    if not job:
        raise HTTPException(404, "Agent job not found")

    import asyncio
    import json

    async def event_stream():
        last_id = None
        while True:
            events = agent_store.list_events(job_id, after_id=last_id)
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
            current = agent_store.get_job(job_id)
            if current and current.status in {"complete", "failed", "cancelled"}:
                yield f"data: {json.dumps({'type': 'done', 'status': current.status, 'job_id': job_id})}\n\n"
                break
            await asyncio.sleep(1.2)

    return StreamingResponse(event_stream(), media_type="text/event-stream")
