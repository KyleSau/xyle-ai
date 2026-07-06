from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from app.config import settings
from app.db.models import Conversation, EvalResultRecord, IndexedFile, SessionLocal, init_db, rebind_engine
from app.orchestrator.core import Orchestrator
from app.reasoning_effort import ReasoningEffort
from app.code_agent.detector import should_use_code_agent
from app.cpp_verify import is_cpp_request
from app.tasks.store import TaskStore
from app.policy.engine import PolicyEngine
from app.providers.base import get_provider
from app.rag.pipeline import RAGPipeline
from app.tools.registry import build_registry
from app.code_agent.tools import register_code_tools
from app.codebase.indexer import CodebaseIndexer
from app.codebase.retrieval import HybridCodeRetriever
from app.codebase.tools import register_codebase_tools
from app.traces.logger import TraceLogger
from app.router.model_router import ModelRouter, ModelRole, ProviderNotConfiguredError
from app.context.debugger import ContextDebugger
from app.prompts.registry import PromptRegistry
from app.artifacts.store import ArtifactStore
from app.providers.image.base import ImageGenerationRequest, get_image_provider
from app.providers.video.base import VideoGenerationRequest, get_video_provider
from app.providers.model3d.base import (
    Hunyuan3DProvider,
    HuggingFace3DProvider,
    LocalScript3DProvider,
    Mock3DProvider,
    get_3d_provider,
)
from app.services.model3d import generate_text_to_3d
from app.mcp.interface import list_mcp_tools
from app.eval.runner import EvalCase, EvalRunner
from app.speech.router import router as speech_router
from app.research.router import router as research_router
from app.web_search.router import router as web_search_router
from app.agent.router import router as agent_router
from app.news.router import router as news_router
from app.video.router import router as video_intel_router
from app.security.router import router as security_router
from app.chat.schema import ChatRequest

app = FastAPI(title="Xyle 1.0", version="0.3.0")
app.include_router(speech_router)
app.include_router(research_router)
app.include_router(web_search_router)
app.include_router(agent_router)
app.include_router(news_router)
app.include_router(video_intel_router)
app.include_router(security_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

policy = PolicyEngine()
rag = RAGPipeline()
registry = build_registry(rag_search=lambda q, k=5: {"chunks": rag.search(q, k)})
register_code_tools(registry)
codebase_indexer = CodebaseIndexer()
code_retriever = HybridCodeRetriever(codebase_indexer)
traces = TraceLogger()
register_codebase_tools(registry, codebase_indexer, code_retriever, traces)
model_router = ModelRouter()
context_debugger = ContextDebugger()
prompt_registry = PromptRegistry()
artifact_store = ArtifactStore()
orchestrator = Orchestrator(
    provider=get_provider(),
    policy=policy,
    rag=rag,
    registry=registry,
    trace_logger=traces,
    model_router=model_router,
    context_debugger=context_debugger,
    prompt_registry=prompt_registry,
    code_retriever=code_retriever,
)
task_store = TaskStore()


@app.on_event("startup")
def startup() -> None:
    if settings.postgres_url:
        rebind_engine(settings.postgres_url)
    init_db()
    if settings.speech_warmup_on_startup:
        import threading

        from app.speech import stt as _stt
        from app.speech import tts as _tts

        def _warm_speech() -> None:
            # TTS first: read-aloud is the most latency-sensitive interaction.
            _tts.warmup()
            _stt.warmup()

        threading.Thread(target=_warm_speech, name="speech-warmup", daemon=True).start()


class ResumeRequest(BaseModel):
    conversation_id: str
    trace_id: str
    approvals: list[dict]
    reasoning_effort: ReasoningEffort = ReasoningEffort.NORMAL
    tool_mode: str = "ask_before_tools"
    model: str | None = None


class ToolApprovalRequest(BaseModel):
    approved: bool


class SettingsUpdate(BaseModel):
    provider: str | None = None
    model: str | None = None
    default_reasoning_effort: str | None = None
    default_tool_mode: str | None = None
    postgres_url: str | None = None


class CodebaseIndexRequest(BaseModel):
    force: bool = False


class ImageGenerateRequest(BaseModel):
    prompt: str
    negative_prompt: str | None = None
    model: str | None = None
    width: int = 1024
    height: int = 1024
    provider: str | None = None


class VideoGenerateRequest(BaseModel):
    prompt: str
    model: str | None = None
    duration_seconds: int = 5
    provider: str | None = None


class TextTo3DRequest(BaseModel):
    prompt: str
    provider: str | None = "hunyuan3d"
    format: str = "glb"
    conversation_id: str | None = None
    options: dict = {}


class ImageTo3DRequest(BaseModel):
    prompt: str = ""
    provider: str | None = "hunyuan3d"
    format: str = "glb"
    image_path: str
    conversation_id: str | None = None
    options: dict = {}


def _result_payload(conversation_id: str, result) -> dict:
    return {
        "conversation_id": conversation_id,
        "status": result.status,
        "answer": result.answer,
        "reasoning_summary": result.reasoning_summary,
        "tool_calls": result.tool_calls,
        "pending_tools": result.pending_tools,
        "citations": result.citations,
        "context_debug": result.context_debug,
        "plan": result.plan,
        "verification": result.verification,
        "trace_id": result.trace_id,
        "task_graph": result.task_graph,
        "task_checkpoints": result.task_checkpoints,
        "task_verifications": result.task_verifications,
        "project_memory": result.project_memory,
        "code_agent": result.code_agent,
        "generation": getattr(result, "generation", None) or {},
    }


@app.get("/api/health")
def health():
    return {"status": "ok", "assistant": "Xyle 1.0", "db": settings.database_url.split("://")[0]}


@app.get("/api/models")
def models():
    return {
        "providers": ["exile-ai", "ollama", "openai-compatible"],
        "default_provider": settings.provider,
        "default_model": settings.model,
        "models": [settings.model, "qwen3.5:9b"],
    }


@app.post("/api/conversations")
def create_conversation():
    with SessionLocal() as db:
        conv = Conversation(title="New chat")
        db.add(conv)
        db.commit()
        db.refresh(conv)
        return {"id": conv.id, "title": conv.title}


@app.delete("/api/conversations/{conversation_id}")
def delete_conversation(conversation_id: str):
    """Permanently delete a conversation and all data tied to it."""
    deleted = orchestrator.conversations.delete_conversation(conversation_id)
    return {"conversation_id": conversation_id, "deleted": deleted}


@app.get("/api/conversations/{conversation_id}/messages")
def get_messages(conversation_id: str):
    msgs = orchestrator.conversations.get_messages(conversation_id)
    return [
        {
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "reasoning_summary": m.reasoning_summary,
            "meta": m.meta,
            "created_at": m.created_at.isoformat(),
        }
        for m in msgs
    ]


@app.post("/api/chat")
async def chat(req: ChatRequest):
    if req.provider and req.provider != settings.provider:
        orchestrator.provider = get_provider(req.provider)

    conversation_id = req.conversation_id
    if not conversation_id:
        with SessionLocal() as db:
            conv = Conversation(title=req.message[:48] or "New chat")
            db.add(conv)
            db.commit()
            db.refresh(conv)
            conversation_id = conv.id

    # The build-verified code agent edits files in workspace_root. Only route to
    # it when explicitly enabled — otherwise coding prompts are answered
    # conversationally (code in the reply) and never modify this repo.
    use_code_agent = settings.code_agent_auto_route and should_use_code_agent(
        req.message, req.reasoning_effort
    )
    if use_code_agent or not req.stream:
        result = await orchestrator.run(
            conversation_id=conversation_id,
            user_message=req.message,
            effort=req.reasoning_effort,
            tool_mode=req.tool_mode,
            model=req.model,
            auto_approve_tools=req.auto_approve_tools or use_code_agent,
            response_depth=req.response_depth,
            response_mode=req.response_mode,
            response_modifier=req.response_modifier,
            temperature=req.temperature,
        )
        return _result_payload(conversation_id, result)

    # A C++ request is generated, compiled (g++/MSVC), and repaired until it builds.
    use_cpp_verify = settings.cpp_verify_enabled and is_cpp_request(req.message)

    if req.stream:
        async def event_stream():
            traces.log("model_call_start", {"message": req.message}, conversation_id)
            if use_cpp_verify:
                stream_source = orchestrator.stream_cpp_verified(
                    conversation_id=conversation_id,
                    user_message=req.message,
                    effort=req.reasoning_effort,
                    model=req.model,
                    temperature=req.temperature,
                    response_depth=req.response_depth,
                )
            else:
                stream_source = orchestrator.stream(
                    conversation_id=conversation_id,
                    user_message=req.message,
                    effort=req.reasoning_effort,
                    tool_mode=req.tool_mode,
                    model=req.model,
                    temperature=req.temperature,
                    response_depth=req.response_depth,
                    response_mode=req.response_mode,
                    response_modifier=req.response_modifier,
                    enable_two_pass=req.enable_two_pass,
                    rag_enabled=req.ragEnabled,
                    web_search_mode=req.web_search_mode,
                )
            async for event in stream_source:
                if isinstance(event, dict):
                    payload = {**event, "conversation_id": conversation_id}
                else:
                    payload = {"type": "token", "content": event, "conversation_id": conversation_id}
                yield f"data: {json.dumps(payload)}\n\n"
            done_payload = {
                "type": "done",
                "conversation_id": conversation_id,
                "generation": orchestrator._last_generation,
                "web_search": orchestrator._last_generation.get("config", {}).get("web_search"),
            }
            yield f"data: {json.dumps(done_payload)}\n\n"

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    raise HTTPException(500, "Unexpected chat routing state")


@app.post("/api/chat/resume")
async def chat_resume(req: ResumeRequest):
    result = await orchestrator.resume_after_approval(
        conversation_id=req.conversation_id,
        trace_id=req.trace_id,
        approvals=req.approvals,
        effort=req.reasoning_effort,
        tool_mode=req.tool_mode,
        model=req.model,
    )
    return _result_payload(req.conversation_id, result)


@app.get("/api/tools/pending/{conversation_id}")
def pending_tools(conversation_id: str):
    rows = orchestrator.approvals.list_pending(conversation_id)
    return [
        {
            "id": r.id,
            "tool": r.tool_name,
            "args": r.tool_args,
            "risk_level": r.risk_level,
            "status": r.status,
            "trace_id": r.trace_id,
        }
        for r in rows
    ]


@app.post("/api/tools/{approval_id}/approve")
async def approve_tool(approval_id: str, req: ToolApprovalRequest):
    row = orchestrator.approvals.resolve(approval_id, req.approved)
    if not row:
        raise HTTPException(404, "Approval not found")
    traces.log(
        "tool_approval",
        {"approval_id": approval_id, "approved": req.approved, "tool": row.tool_name},
        row.conversation_id,
    )
    return {"id": approval_id, "status": row.status, "tool": row.tool_name}


@app.post("/api/files/upload")
async def upload_file(file: UploadFile = File(...)):
    from app.files.analyzer import detect_source_type

    try:
        source_type, kind = detect_source_type(file.filename or "", file.content_type)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    ext = Path(file.filename or "").suffix.lower() or {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "image/gif": ".gif",
        "pdf": ".pdf",
        "txt": ".txt",
        "markdown": ".md",
    }.get(source_type, "")

    file_id = str(uuid.uuid4())
    dest = settings.uploads_dir / f"{file_id}{ext}"
    filename = file.filename or dest.name
    with dest.open("wb") as handle:
        shutil.copyfileobj(file.file, handle)

    with SessionLocal() as db:
        db.add(
            IndexedFile(
                id=file_id,
                filename=filename,
                source_type=source_type,
                status="uploaded",
                path=str(dest),
            )
        )
        db.commit()

    chunk_count = 0
    if kind == "document":
        chunk_count = rag.index_file(file_id, filename, dest, source_type)
    else:
        with SessionLocal() as db:
            row = db.get(IndexedFile, file_id)
            if row:
                row.status = "ready"
                db.commit()

    traces.log(
        "file_uploaded",
        {"file_id": file_id, "filename": filename, "kind": kind, "chunks": chunk_count},
    )
    return {
        "file_id": file_id,
        "filename": filename,
        "source_type": source_type,
        "kind": kind,
        "status": "indexed" if chunk_count else "ready",
        "chunk_count": chunk_count,
        "preview_url": f"/api/files/{file_id}/content",
    }


class AnalyzeFilesRequest(BaseModel):
    file_ids: list[str]
    question: str | None = None


@app.post("/api/files/analyze")
async def analyze_uploaded_files(req: AnalyzeFilesRequest):
    from app.files.analyzer import analyze_files

    if not req.file_ids:
        raise HTTPException(400, "file_ids is required")
    try:
        result = await analyze_files(req.file_ids, req.question, rag=rag)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    traces.log("files_analyzed", {"file_ids": req.file_ids, "question": req.question})
    return result


@app.get("/api/files/{file_id}/content")
def get_file_content(file_id: str):
    from app.files.analyzer import content_type_for_record

    with SessionLocal() as db:
        record = db.get(IndexedFile, file_id)
        if not record:
            raise HTTPException(404, "File not found")
    path = Path(record.path)
    if not path.exists():
        raise HTTPException(404, "File missing on disk")
    return FileResponse(path, media_type=content_type_for_record(record), filename=record.filename)


@app.get("/api/files")
def list_files():
    with SessionLocal() as db:
        files = db.query(IndexedFile).order_by(IndexedFile.created_at.desc()).all()
        return [
            {
                "id": f.id,
                "filename": f.filename,
                "source_type": f.source_type,
                "status": f.status,
                "chunk_count": f.chunk_count,
                "created_at": f.created_at.isoformat(),
            }
            for f in files
        ]


@app.delete("/api/files/{file_id}")
def delete_file(file_id: str, confirm: bool = False):
    if not confirm:
        raise HTTPException(400, "Set confirm=true to delete indexed file")
    with SessionLocal() as db:
        record = db.get(IndexedFile, file_id)
        if not record:
            raise HTTPException(404, "File not found")
        path = Path(record.path)
        if path.exists():
            path.unlink()
        rag.delete_file(file_id)
        db.delete(record)
        db.commit()
    traces.log("file_deleted", {"file_id": file_id})
    return {"deleted": file_id}


@app.get("/api/traces")
def list_traces(limit: int = 100, conversation_id: str | None = None):
    rows = traces.list_traces(limit, conversation_id)
    return [
        {
            "id": t.id,
            "conversation_id": t.conversation_id,
            "event_type": t.event_type,
            "payload": t.payload,
            "created_at": t.created_at.isoformat(),
        }
        for t in rows
    ]


@app.get("/api/traces/{trace_id}")
def get_trace(trace_id: str):
    row = traces.get_trace(trace_id)
    if not row:
        raise HTTPException(404, "Trace not found")
    return {
        "id": row.id,
        "conversation_id": row.conversation_id,
        "event_type": row.event_type,
        "payload": row.payload,
        "created_at": row.created_at.isoformat(),
    }


@app.get("/api/tasks")
def list_tasks(limit: int = 50, conversation_id: str | None = None):
    graphs = task_store.list_graphs(limit=limit, conversation_id=conversation_id)
    return [g.to_dict() for g in graphs]


@app.get("/api/tasks/{graph_id}")
def get_task_graph(graph_id: str):
    graph = task_store.load_graph(graph_id)
    if not graph:
        raise HTTPException(404, "Task graph not found")
    return {
        "graph": graph.to_dict(),
        "checkpoints": task_store.get_checkpoints(graph_id),
        "verifications": task_store.get_verifications(graph_id),
    }


@app.get("/api/tasks/{graph_id}/export")
def export_task_graph(graph_id: str):
    graph = task_store.load_graph(graph_id)
    if not graph:
        raise HTTPException(404, "Task graph not found")
    return {
        "graph": graph.to_dict(),
        "checkpoints": task_store.get_checkpoints(graph_id),
        "verifications": task_store.get_verifications(graph_id),
    }


@app.get("/api/traces/export/jsonl")
def export_traces(limit: int = 1000):
    path = traces.export_jsonl(limit=limit)
    return FileResponse(path, media_type="application/x-ndjson", filename=path.name)


@app.get("/api/context/{trace_id}")
def get_context_debug(trace_id: str):
    snap = context_debugger.get(trace_id)
    if not snap:
        raise HTTPException(404, "Context snapshot not found")
    return snap.to_dict()


@app.get("/api/models/routes")
def model_routes():
    return {"routes": {role.value: model_router.get_route(role) for role in ModelRole}}


@app.post("/api/codebase/index")
def index_codebase(req: CodebaseIndexRequest):
    result = codebase_indexer.index(force=req.force)
    traces.log("codebase_indexed", result)
    return result


@app.get("/api/codebase/status")
def codebase_status():
    return {
        "root": str(codebase_indexer.root),
        "files": len(codebase_indexer.files),
        "symbols": len(codebase_indexer.symbols),
        "chunks": len(codebase_indexer.chunks),
    }


@app.get("/api/codebase/search")
def codebase_search(q: str, limit: int = 10):
    return {"keyword": codebase_indexer.keyword_search(q, limit), "symbols": codebase_indexer.symbol_lookup(q, limit)}


@app.get("/api/mcp/tools")
def mcp_tools():
    return {"tools": list_mcp_tools(registry)}


@app.get("/api/artifacts")
def list_artifacts(limit: int = 50, artifact_type: str | None = None):
    return artifact_store.list(limit=limit, artifact_type=artifact_type)


@app.get("/api/artifacts/{artifact_id}")
def get_artifact(artifact_id: str):
    row = artifact_store.get(artifact_id)
    if not row:
        raise HTTPException(404, "Artifact not found")
    if row["type"] == "model_3d":
        return artifact_store.to_model3d_artifact(artifact_id)
    if row["type"] == "image":
        return artifact_store.to_image_artifact(artifact_id)
    return row


@app.get("/api/artifacts/{artifact_id}/file")
def get_artifact_file(artifact_id: str):
    try:
        path = artifact_store.resolve_file_path(artifact_id)
    except FileNotFoundError:
        raise HTTPException(404, "Artifact file not found")
    except PermissionError as exc:
        raise HTTPException(403, str(exc))
    media = {
        ".glb": "model/gltf-binary",
        ".gltf": "model/gltf+json",
        ".obj": "text/plain",
        ".fbx": "application/octet-stream",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
    }
    return FileResponse(path, media_type=media.get(path.suffix.lower(), "application/octet-stream"), filename=path.name)


@app.post("/api/3d/text-to-3d")
async def text_to_3d(req: TextTo3DRequest):
    if not req.prompt.strip():
        raise HTTPException(400, "prompt is required")

    conversation_id = req.conversation_id
    if not conversation_id:
        with SessionLocal() as db:
            conv = Conversation(title=f"3D: {req.prompt[:40]}")
            db.add(conv)
            db.commit()
            db.refresh(conv)
            conversation_id = conv.id

    result = await generate_text_to_3d(
        prompt=req.prompt.strip(),
        provider_name=req.provider,
        output_format=req.format,
        options=req.options,
        artifact_store=artifact_store,
        trace_logger=traces,
        conversation_id=conversation_id,
        allow_mock_fallback=settings.allow_mock_3d,
    )

    if not result.get("ok"):
        return result

    artifact = result["artifact"]
    mock_label = " **[MOCK MODE — sample model, not real generation]**" if result.get("mock") else ""
    assistant_text = (
        f"Created 3D model from prompt: _{req.prompt.strip()}_\n\n"
        f"Provider: `{artifact['provider']}`{mock_label}\n\n"
        f"{result.get('message', '')}"
    )

    orchestrator.conversations.add_message(conversation_id, "user", f"Create 3D model: {req.prompt.strip()}")
    orchestrator.conversations.add_message(
        conversation_id,
        "assistant",
        assistant_text,
        reasoning_summary="3D model generation completed.",
        meta={"model_3d": artifact, "timeline": result.get("timeline", []), "trace_id": result.get("trace_id")},
    )

    return {
        "ok": True,
        "mock": result.get("mock", False),
        "conversation_id": conversation_id,
        "message": assistant_text,
        "artifact": artifact,
        "timeline": result.get("timeline", []),
        "trace_id": result.get("trace_id"),
    }


@app.post("/api/3d/image-to-3d")
async def image_to_3d(req: ImageTo3DRequest):
    provider, used_mock = get_3d_provider(req.provider, allow_mock_fallback=settings.allow_mock_3d)
    if not used_mock and not provider.get_status().get("configured"):
        return {"ok": False, "error": f"Provider {provider.name} not configured"}
    result = await provider.image_to_3d(req.image_path, req.prompt, req.options)
    if not result.get("ok"):
        return result
    artifact = artifact_store.save_model_3d(
        source_path=result["path"],
        source_prompt=req.prompt or "image_to_3d",
        provider=result.get("provider", provider.name),
        output_format=result.get("format", req.format),
        metadata=result.get("metadata"),
        mock=bool(result.get("mock") or used_mock),
    )
    traces.log("image_to_3d_complete", {"artifact_id": artifact["id"]}, req.conversation_id)
    return {"ok": True, "mock": bool(result.get("mock") or used_mock), "artifact": artifact}


@app.get("/api/3d/providers/status")
def model3d_provider_status():
    return {
        "default_provider": settings.default_3d_provider,
        "providers": {
            "mock3d": Mock3DProvider().get_status(),
            "hunyuan3d": Hunyuan3DProvider(settings.hunyuan3d_base_url, settings.hunyuan3d_api_key).get_status(),
            "local_script": LocalScript3DProvider(settings.local_3d_script_path).get_status(),
            "huggingface": HuggingFace3DProvider(settings.huggingface_base_url).get_status(),
        },
    }


@app.post("/api/image/generate")
async def generate_image(req: ImageGenerateRequest):
    provider_name = req.provider
    if not provider_name:
        try:
            route = model_router.get_route(ModelRole.IMAGE_GENERATION)
            provider_name = route["provider"]
        except ProviderNotConfiguredError as exc:
            if settings.allow_mock_image:
                provider_name = "mockimage"
            else:
                return {"ok": False, "error": str(exc)}

    provider, used_mock = get_image_provider(provider_name, allow_mock_fallback=settings.allow_mock_image)
    result = await provider.generate_image(
        ImageGenerationRequest(
            prompt=req.prompt,
            negative_prompt=req.negative_prompt,
            model=req.model,
            width=req.width,
            height=req.height,
        )
    )
    if result.get("ok") and result.get("path"):
        artifact = artifact_store.save_image(
            source_path=result["path"],
            source_prompt=req.prompt,
            provider=result.get("provider", provider.name),
            metadata=result.get("metadata"),
            mock=bool(result.get("mock") or used_mock),
        )
        result["artifact"] = artifact
        if result.get("message"):
            result["assistant_message"] = result["message"]
    traces.log("image_generation", {"prompt": req.prompt, "result": {"ok": result.get("ok"), "mock": result.get("mock")}})
    return result


@app.post("/api/video/generate")
async def generate_video(req: VideoGenerateRequest):
    try:
        route = model_router.get_route(ModelRole.VIDEO_GENERATION)
        provider_name = req.provider or route["provider"]
    except ProviderNotConfiguredError as exc:
        return {"ok": False, "error": str(exc)}
    provider = get_video_provider(provider_name)
    result = await provider.generate_video(
        VideoGenerationRequest(prompt=req.prompt, model=req.model or route.get("model"), duration_seconds=req.duration_seconds)
    )
    if result.get("ok"):
        artifact = artifact_store.save(
            artifact_type="video",
            path=result.get("path"),
            metadata={"prompt": req.prompt, "provider": provider.name},
        )
        result["artifact"] = artifact
    traces.log("video_generation", {"prompt": req.prompt, "result": result})
    return result


@app.get("/api/prompts")
def list_prompts():
    return {"prompts": prompt_registry.list_prompts(), "active_versions": prompt_registry.active_versions()}


@app.post("/api/evals/run")
async def run_evals():
    runner = EvalRunner(prompt_registry)

    async def code_retrieval_eval():
        retrieval = code_retriever.retrieve("ConversationManager build_context", limit=5)
        passed = any("manager" in (c.get("file_path", "").lower()) or "context" in (c.get("text", "").lower()) for c in retrieval["chunks"])
        if not retrieval["chunks"]:
            codebase_indexer.index(force=False)
            retrieval = code_retriever.retrieve("ConversationManager build_context", limit=5)
            passed = bool(retrieval["chunks"])
        return {"passed": passed, "model_provider": "local-index", "tools_used": ["hybrid_code_search"], "trace_id": str(uuid.uuid4())}

    async def memory_eval():
        from app.conversation.manager import ContextBuilder, TokenBudgetManager

        budget = TokenBudgetManager(max_tokens=200)
        msgs = [{"role": "system", "content": "sys"}] + [{"role": "user", "content": f"msg {i}"} for i in range(20)]
        trimmed, summarized = budget.trim_messages(msgs)
        return {
            "passed": summarized and len(trimmed) < len(msgs),
            "model_provider": settings.provider,
            "failure_reason": None if summarized else "summarization not triggered",
        }

    async def image_not_configured_eval():
        provider, _ = get_image_provider("comfyui", allow_mock_fallback=False)
        result = await provider.generate_image(ImageGenerationRequest(prompt="test"))
        return {"passed": result.get("ok") is False and "not configured" in result.get("error", "").lower(), "model_provider": "comfyui"}

    cases = [
        EvalCase("codebase_retrieval", "code_retrieval", "hybrid_search", code_retrieval_eval),
        EvalCase("conversation_memory", "conversation_memory", "context_trim", memory_eval),
        EvalCase("image_provider_missing", "image_provider", "not_configured", image_not_configured_eval),
    ]
    results = await runner.run_all(cases)
    with SessionLocal() as db:
        for row in results:
            db.add(
                EvalResultRecord(
                    eval_name=row["eval_name"],
                    category=row["category"],
                    task_type=row["task_type"],
                    model_provider=row.get("model_provider", ""),
                    prompt_versions=row.get("prompt_versions"),
                    reasoning_effort=row.get("reasoning_effort", ""),
                    passed="true" if row.get("passed") else "false",
                    tokens=row.get("tokens", 0),
                    latency_ms=row.get("latency_ms", 0),
                    tools_used=row.get("tools_used"),
                    failure_reason=row.get("failure_reason"),
                    trace_id=row.get("trace_id"),
                )
            )
        db.commit()
    return {"results": results}


@app.get("/api/evals")
def list_eval_results(limit: int = 50):
    with SessionLocal() as db:
        rows = db.query(EvalResultRecord).order_by(EvalResultRecord.created_at.desc()).limit(limit).all()
        return [
            {
                "id": r.id,
                "eval_name": r.eval_name,
                "category": r.category,
                "task_type": r.task_type,
                "passed": r.passed == "true",
                "latency_ms": r.latency_ms,
                "failure_reason": r.failure_reason,
                "trace_id": r.trace_id,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]


class QualityEvalRequest(BaseModel):
    prompt_ids: list[str] | None = None
    run_baseline: bool = True
    run_experiment: bool = True
    judge_model: str | None = None
    notes: str = ""


@app.post("/api/evals/quality/run")
async def run_quality_evals(req: QualityEvalRequest):
    from app.eval.quality import run_quality_suite

    result = await run_quality_suite(
        prompt_ids=req.prompt_ids,
        run_baseline=req.run_baseline,
        run_experiment=req.run_experiment,
        judge_model=req.judge_model,
        notes=req.notes,
    )
    return result


@app.get("/api/evals/quality/prompts")
def list_quality_eval_prompts():
    from app.eval.quality import load_prompts

    return {"prompts": load_prompts()}


@app.get("/api/evals/quality/runs")
def list_quality_eval_runs(limit: int = 25):
    from app.eval.quality import list_runs

    return {"runs": list_runs(limit=limit)}


@app.get("/api/evals/quality/runs/{run_id}")
def get_quality_eval_run(run_id: str):
    from app.eval.quality import get_run

    record = get_run(run_id)
    if not record:
        raise HTTPException(404, "Eval run not found")
    return record


@app.get("/api/llm/diagnostics")
def llm_diagnostics():
    """Static LLM/pipeline configuration for the /debug/llm panel."""
    from app.generation.config import PROVIDER_CAPS, check_model_variant
    from app.llm.response_pipeline import PIPELINE_MODES, settings_for_mode
    from app.prompts.system_prompt import POLICY_INJECTION_SUFFIX, XYLE_SYSTEM_PROMPT

    provider_name = settings.provider.lower()
    caps = PROVIDER_CAPS.get(provider_name)
    endpoint = settings.ollama_base_url if provider_name in {"exile-ai", "ollama"} else settings.openai_base_url
    return {
        "provider": settings.provider,
        "model": settings.model,
        "endpoint": endpoint,
        "output_token_field": caps.output_token_field if caps else "max_tokens",
        "chat_format": "/api/chat (messages)" if provider_name in {"exile-ai", "ollama"} else "/v1/chat/completions (messages)",
        "max_output_tokens": settings.max_output_tokens,
        "default_reasoning_effort": settings.default_reasoning_effort,
        "response_pipeline_enabled": settings.response_pipeline_enabled,
        "model_warnings": check_model_variant(settings.model),
        "system_prompt": XYLE_SYSTEM_PROMPT + POLICY_INJECTION_SUFFIX,
        "pipeline_modes": {m: settings_for_mode(m).to_dict() for m in PIPELINE_MODES},
        "depth_to_max_tokens": {
            "concise": 1024, "balanced": 2048, "detailed": 3072, "deep_dive": 4096,
        },
        "eval_thresholds": {
            "max_latency_ms": settings.eval_max_latency_ms,
            "min_avg_improvement": settings.eval_min_avg_improvement,
            "min_pass_rate": settings.eval_min_pass_rate,
        },
    }


class ClassifyRequest(BaseModel):
    message: str
    response_mode: str | None = None


@app.post("/api/llm/classify")
def classify_message(req: ClassifyRequest):
    from app.llm.task_router import classify_task

    return classify_task(req.message, explicit_mode=req.response_mode).to_dict()


@app.get("/api/settings")
def get_settings():
    return {
        "provider": settings.provider,
        "model": settings.model,
        "ollama_base_url": settings.ollama_base_url,
        "openai_base_url": settings.openai_base_url,
        "postgres_url": settings.postgres_url or settings.database_url,
        "default_reasoning_effort": settings.default_reasoning_effort,
        "default_tool_mode": settings.default_tool_mode,
        "max_context_tokens": settings.max_context_tokens,
        "max_output_tokens": settings.max_output_tokens,
        "exact_turn_count": settings.exact_turn_count,
        "embedding_model": settings.embedding_model,
        "lancedb_path": str(settings.lance_dir),
        "sandbox_timeout": settings.sandbox_timeout,
        "workspace_root": str(settings.workspace_root_path),
        "comfyui_base_url": settings.comfyui_base_url or None,
        "allow_mock_image": settings.allow_mock_image,
        "allow_mock_3d": settings.allow_mock_3d,
        "default_3d_provider": settings.default_3d_provider,
        "hunyuan3d_base_url": settings.hunyuan3d_base_url or None,
        "codebase_files_indexed": len(codebase_indexer.files),
    }


@app.put("/api/settings")
def update_settings(update: SettingsUpdate):
    if update.provider:
        settings.provider = update.provider
        orchestrator.provider = get_provider(update.provider)
    if update.model:
        settings.model = update.model
    if update.default_reasoning_effort:
        settings.default_reasoning_effort = update.default_reasoning_effort
    if update.default_tool_mode:
        settings.default_tool_mode = update.default_tool_mode
    if update.postgres_url:
        settings.postgres_url = update.postgres_url
        rebind_engine(update.postgres_url)
    return get_settings()


@app.get("/api/cron/news")
async def cron_news(secret: str = ""):
    if settings.cron_secret and secret != settings.cron_secret:
        raise HTTPException(403, "Invalid cron secret")
    from app.news.scheduler import execute_scheduled_news

    job_id = await execute_scheduled_news(run_type="daily")
    return {"ok": True, "job_id": job_id}


@app.get("/api/cron/video")
async def cron_video(secret: str = ""):
    if settings.cron_secret and secret != settings.cron_secret:
        raise HTTPException(403, "Invalid cron secret")
    from app.video.scheduler import run_scheduled_video_ingest

    jobs = await run_scheduled_video_ingest()
    return {"ok": True, "jobs": jobs}
