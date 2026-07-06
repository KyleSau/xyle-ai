from __future__ import annotations

import asyncio
import json
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.config import settings


ALLOWED_3D_EXTENSIONS = {".glb", ".gltf", ".obj", ".fbx"}
MAX_3D_FILE_BYTES = 100 * 1024 * 1024  # 100 MB


@dataclass
class TextTo3DOptions:
    style: str = "game_asset"
    polycount: str = "medium"
    texture: bool = True


class Model3DProvider:
    name: str = "base"

    async def text_to_3d(self, prompt: str, options: dict[str, Any] | None = None) -> dict[str, Any]:
        raise NotImplementedError

    async def image_to_3d(self, image_path: str, prompt: str, options: dict[str, Any] | None = None) -> dict[str, Any]:
        raise NotImplementedError

    def list_models(self) -> list[str]:
        return []

    def get_status(self) -> dict[str, Any]:
        return {"provider": self.name, "configured": False}


class Mock3DProvider(Model3DProvider):
    """Development mock — returns bundled sample GLB, clearly labeled."""

    name = "mock3d"

    def __init__(self) -> None:
        self.sample_path = Path(__file__).resolve().parents[2] / "assets" / "models" / "sample.glb"

    def get_status(self) -> dict[str, Any]:
        return {
            "provider": self.name,
            "configured": True,
            "mode": "mock",
            "note": "Returns bundled sample.glb for UI/dev testing — not real generation",
        }

    async def text_to_3d(self, prompt: str, options: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.sample_path.exists():
            return {"ok": False, "error": f"Mock sample model missing at {self.sample_path}"}
        size = self.sample_path.stat().st_size
        if size > MAX_3D_FILE_BYTES:
            return {"ok": False, "error": "Sample model exceeds max file size"}
        return {
            "ok": True,
            "mock": True,
            "provider": self.name,
            "format": "glb",
            "path": str(self.sample_path),
            "source_prompt": prompt,
            "message": "MOCK MODE: Using bundled sample.glb — not a real text-to-3D generation.",
            "metadata": {
                "vertices": None,
                "faces": None,
                "textures": [],
                "generation_options": options or {},
                "mock": True,
            },
        }

    async def image_to_3d(self, image_path: str, prompt: str, options: dict[str, Any] | None = None) -> dict[str, Any]:
        result = await self.text_to_3d(prompt or "image_to_3d", options)
        result["message"] = "MOCK MODE: image-to-3D not implemented — returned sample.glb instead."
        return result


class Hunyuan3DProvider(Model3DProvider):
    name = "hunyuan3d"

    def __init__(self, base_url: str = "", api_key: str = "") -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    def get_status(self) -> dict[str, Any]:
        return {
            "provider": self.name,
            "configured": bool(self.base_url),
            "base_url": self.base_url or None,
        }

    async def text_to_3d(self, prompt: str, options: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.base_url:
            return {"ok": False, "error": "Hunyuan3D provider not configured — set XYLE_HUNYUAN3D_BASE_URL"}
        from app.providers.model3d.hunyuan_client import generate_hunyuan3d

        output_format = str((options or {}).get("format") or "glb")
        try:
            return await generate_hunyuan3d(
                base_url=self.base_url,
                api_key=self.api_key,
                prompt=prompt,
                generate_path=settings.hunyuan3d_generate_path,
                output_format=output_format,
                options=options,
                timeout_seconds=float(settings.model3d_timeout),
            )
        except Exception as exc:
            return {"ok": False, "error": f"Hunyuan3D generation failed: {exc}", "provider": self.name}

    async def image_to_3d(self, image_path: str, prompt: str, options: dict[str, Any] | None = None) -> dict[str, Any]:
        merged = {**(options or {}), "image_path": image_path}
        return await self.text_to_3d(prompt or "image_to_3d", merged)


class LocalScript3DProvider(Model3DProvider):
    name = "local_script"

    def __init__(self, script_path: str = "") -> None:
        self.script_path = script_path

    def get_status(self) -> dict[str, Any]:
        return {"provider": self.name, "configured": bool(self.script_path and Path(self.script_path).exists())}

    async def text_to_3d(self, prompt: str, options: dict[str, Any] | None = None) -> dict[str, Any]:
        script = Path(self.script_path) if self.script_path else None
        if not script or not script.exists():
            return {
                "ok": False,
                "error": "LocalScript3D provider not configured — set XYLE_LOCAL_3D_SCRIPT_PATH to an executable script",
                "provider": self.name,
            }

        output_format = str((options or {}).get("format") or "glb")
        suffix = f".{output_format.lstrip('.')}"
        out_path = Path(tempfile.gettempdir()) / f"xyle_local3d_{uuid.uuid4().hex}{suffix}"
        cmd = [
            str(script),
            "--prompt",
            prompt,
            "--output",
            str(out_path),
            "--format",
            output_format,
        ]
        if options:
            cmd.extend(["--options", json.dumps(options)])

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            detail = stderr.decode("utf-8", errors="replace").strip() or stdout.decode("utf-8", errors="replace").strip()
            return {"ok": False, "error": f"Local 3D script failed ({proc.returncode}): {detail}", "provider": self.name}
        if not out_path.exists() or out_path.stat().st_size == 0:
            return {"ok": False, "error": "Local 3D script did not produce an output file", "provider": self.name}
        if out_path.stat().st_size > MAX_3D_FILE_BYTES:
            return {"ok": False, "error": "Generated model exceeds max file size", "provider": self.name}
        return {
            "ok": True,
            "provider": self.name,
            "format": output_format,
            "path": str(out_path),
            "source_prompt": prompt,
            "metadata": {"generation_options": options or {}, "script_path": str(script)},
        }

    async def image_to_3d(self, image_path: str, prompt: str, options: dict[str, Any] | None = None) -> dict[str, Any]:
        merged = {**(options or {}), "image_path": image_path}
        return await self.text_to_3d(prompt or "image_to_3d", merged)


class HuggingFace3DProvider(Model3DProvider):
    name = "huggingface"

    def __init__(self, base_url: str = "") -> None:
        self.base_url = base_url

    def get_status(self) -> dict[str, Any]:
        return {"provider": self.name, "configured": bool(self.base_url)}

    async def text_to_3d(self, prompt: str, options: dict[str, Any] | None = None) -> dict[str, Any]:
        return {"ok": False, "error": "HuggingFace 3D provider not configured", "provider": self.name}


def get_3d_provider(name: str | None = None, *, allow_mock_fallback: bool | None = None) -> tuple[Model3DProvider, bool]:
    """Return provider and whether mock fallback was used."""
    if allow_mock_fallback is None:
        allow_mock_fallback = settings.allow_mock_3d

    provider_name = (name or settings.default_3d_provider or "hunyuan3d").lower()
    if provider_name == "mock3d":
        return Mock3DProvider(), True
    if provider_name == "hunyuan3d":
        prov = Hunyuan3DProvider(settings.hunyuan3d_base_url, settings.hunyuan3d_api_key)
        if not prov.get_status()["configured"] and allow_mock_fallback:
            return Mock3DProvider(), True
        return prov, False
    if provider_name == "local_script":
        prov = LocalScript3DProvider(settings.local_3d_script_path)
        if not prov.get_status()["configured"] and allow_mock_fallback:
            return Mock3DProvider(), True
        return prov, False
    if provider_name == "huggingface":
        prov = HuggingFace3DProvider(settings.huggingface_base_url)
        if not prov.get_status()["configured"] and allow_mock_fallback:
            return Mock3DProvider(), True
        return prov, False
    raise ValueError(f"Unknown 3D provider: {provider_name}")
