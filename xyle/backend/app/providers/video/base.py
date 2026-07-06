from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class VideoGenerationRequest:
    prompt: str
    model: str | None = None
    duration_seconds: int = 5
    fps: int = 24
    width: int = 768
    height: int = 432
    seed: int | None = None
    reference_image: str | None = None
    output_format: str = "mp4"


class VideoProvider:
    name: str = "base"

    async def generate_video(self, request: VideoGenerationRequest) -> dict[str, Any]:
        raise NotImplementedError

    async def image_to_video(self, image_path: str, prompt: str, options: dict | None = None) -> dict[str, Any]:
        raise NotImplementedError

    def list_models(self) -> list[str]:
        return []

    def get_status(self) -> dict[str, Any]:
        return {"provider": self.name, "configured": False}


class ComfyUIVideoProvider(VideoProvider):
    name = "comfyui"

    def __init__(self, base_url: str = "") -> None:
        self.base_url = base_url.rstrip("/")

    async def generate_video(self, request: VideoGenerationRequest) -> dict[str, Any]:
        if not self.base_url:
            return {"ok": False, "error": "video generation provider not configured — set XYLE_COMFYUI_BASE_URL"}
        return {"ok": False, "error": "ComfyUI video provider stub", "provider": self.name}


class HuggingFaceVideoProvider(VideoProvider):
    name = "huggingface"

    async def generate_video(self, request: VideoGenerationRequest) -> dict[str, Any]:
        return {"ok": False, "error": "HuggingFace video provider not configured", "provider": self.name}


class ReplicateVideoProvider(VideoProvider):
    name = "replicate"

    def __init__(self, base_url: str = "") -> None:
        self.base_url = base_url

    async def generate_video(self, request: VideoGenerationRequest) -> dict[str, Any]:
        return {"ok": False, "error": "Replicate video provider not configured — set XYLE_REPLICATE_BASE_URL", "provider": self.name}


def get_video_provider(name: str | None = None) -> VideoProvider:
    from app.config import settings

    provider = (name or "comfyui").lower()
    if provider == "comfyui":
        return ComfyUIVideoProvider(getattr(settings, "comfyui_base_url", ""))
    if provider == "huggingface":
        return HuggingFaceVideoProvider()
    if provider == "replicate":
        return ReplicateVideoProvider(getattr(settings, "replicate_base_url", ""))
    raise ValueError(f"Unknown video provider: {provider}")
