from __future__ import annotations

import asyncio
import uuid
from typing import Any

from app.artifacts.store import ArtifactStore
from app.providers.model3d.base import get_3d_provider


async def generate_text_to_3d(
    *,
    prompt: str,
    provider_name: str | None,
    output_format: str,
    options: dict[str, Any],
    artifact_store: ArtifactStore,
    trace_logger=None,
    conversation_id: str | None = None,
    allow_mock_fallback: bool | None = None,
) -> dict[str, Any]:
    trace_id = str(uuid.uuid4())
    timeline = [{"step": "create_3d_model", "status": "started", "prompt": prompt[:200]}]

    if trace_logger:
        trace_logger.log("create_3d_model_started", {"prompt": prompt, "provider": provider_name}, conversation_id)

    try:
        provider, used_mock = get_3d_provider(provider_name, allow_mock_fallback=allow_mock_fallback)
    except ValueError as exc:
        return {"ok": False, "error": str(exc), "timeline": timeline}

    timeline.append({"step": "provider_selected", "provider": provider.name, "mock_fallback": used_mock})

    try:
        result = await asyncio.wait_for(provider.text_to_3d(prompt, options), timeout=300)
    except asyncio.TimeoutError:
        return {"ok": False, "error": "3D generation timed out", "timeline": timeline}

    if not result.get("ok"):
        if trace_logger:
            trace_logger.log("create_3d_model_failed", result, conversation_id)
        timeline.append({"step": "generation_failed", "error": result.get("error")})
        return {**result, "timeline": timeline}

    artifact = artifact_store.save_model_3d(
        source_path=result["path"],
        source_prompt=prompt,
        provider=result.get("provider", provider.name),
        output_format=result.get("format", output_format),
        metadata=result.get("metadata"),
        source_trace_id=trace_id,
        mock=bool(result.get("mock") or used_mock),
    )
    timeline.append({"step": "artifact_saved", "artifact_id": artifact["id"]})
    timeline.append({"step": "model_ready", "preview_url": artifact["preview_url"]})

    if trace_logger:
        trace_logger.log(
            "create_3d_model_complete",
            {"artifact_id": artifact["id"], "provider": artifact["provider"], "mock": artifact["metadata"].get("mock")},
            conversation_id,
        )

    return {
        "ok": True,
        "mock": bool(result.get("mock") or used_mock),
        "message": result.get("message", "3D model generated."),
        "artifact": artifact,
        "timeline": timeline,
        "trace_id": trace_id,
    }
