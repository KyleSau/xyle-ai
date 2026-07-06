from __future__ import annotations

import tempfile
import uuid
from pathlib import Path
from typing import Any

import httpx


def _auth_headers(api_key: str) -> dict[str, str]:
    if not api_key:
        return {}
    if api_key.lower().startswith("bearer "):
        return {"Authorization": api_key}
    return {"Authorization": f"Bearer {api_key}"}


async def _save_binary(content: bytes, suffix: str) -> str:
    out_path = Path(tempfile.gettempdir()) / f"xyle_3d_{uuid.uuid4().hex}{suffix}"
    out_path.write_bytes(content)
    return str(out_path)


async def _download_url(client: httpx.AsyncClient, url: str, suffix: str) -> str:
    resp = await client.get(url)
    resp.raise_for_status()
    return await _save_binary(resp.content, suffix)


async def generate_hunyuan3d(
    *,
    base_url: str,
    api_key: str = "",
    prompt: str,
    generate_path: str = "/api/text-to-3d",
    output_format: str = "glb",
    options: dict[str, Any] | None = None,
    timeout_seconds: float = 300.0,
) -> dict[str, Any]:
    base = base_url.rstrip("/")
    path = generate_path if generate_path.startswith("/") else f"/{generate_path}"
    suffix = f".{output_format.lstrip('.')}"
    body = {"prompt": prompt, "format": output_format, **(options or {})}
    headers = {"Content-Type": "application/json", **_auth_headers(api_key)}

    async with httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=True) as client:
        resp = await client.post(f"{base}{path}", json=body, headers=headers)

        if resp.status_code >= 400:
            detail = resp.text[:500]
            return {"ok": False, "error": f"Hunyuan3D request failed ({resp.status_code}): {detail}", "provider": "hunyuan3d"}

        content_type = (resp.headers.get("content-type") or "").lower()
        if "json" not in content_type:
            if len(resp.content) < 128:
                return {"ok": False, "error": "Hunyuan3D returned an empty model payload", "provider": "hunyuan3d"}
            saved = await _save_binary(resp.content, suffix)
            return {
                "ok": True,
                "provider": "hunyuan3d",
                "format": output_format,
                "path": saved,
                "source_prompt": prompt,
                "metadata": {"generation_options": options or {}, "endpoint": path},
            }

        payload = resp.json()
        if payload.get("ok") is False:
            return {"ok": False, "error": payload.get("error") or "Hunyuan3D generation failed", "provider": "hunyuan3d"}

        for key in ("path", "file_path", "model_path"):
            local_path = payload.get(key)
            if local_path and Path(str(local_path)).exists():
                return {
                    "ok": True,
                    "provider": "hunyuan3d",
                    "format": payload.get("format", output_format),
                    "path": str(local_path),
                    "source_prompt": prompt,
                    "metadata": payload.get("metadata") or {"generation_options": options or {}},
                }

        for key in ("url", "model_url", "download_url", "file_url"):
            url = payload.get(key)
            if url:
                saved = await _download_url(client, str(url), suffix)
                return {
                    "ok": True,
                    "provider": "hunyuan3d",
                    "format": payload.get("format", output_format),
                    "path": saved,
                    "source_prompt": prompt,
                    "metadata": payload.get("metadata") or {"generation_options": options or {}, "source_url": url},
                }

        nested = payload.get("artifact") or payload.get("data") or {}
        if isinstance(nested, dict):
            for key in ("path", "url", "model_url"):
                value = nested.get(key)
                if not value:
                    continue
                if str(value).startswith(("http://", "https://")):
                    saved = await _download_url(client, str(value), suffix)
                elif Path(str(value)).exists():
                    saved = str(value)
                else:
                    continue
                return {
                    "ok": True,
                    "provider": "hunyuan3d",
                    "format": nested.get("format", output_format),
                    "path": saved,
                    "source_prompt": prompt,
                    "metadata": nested.get("metadata") or {"generation_options": options or {}},
                }

        return {
            "ok": False,
            "error": "Hunyuan3D response did not include a downloadable model file",
            "provider": "hunyuan3d",
        }
