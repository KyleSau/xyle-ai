from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ImageGenerationRequest:
    prompt: str
    negative_prompt: str | None = None
    model: str | None = None
    width: int = 1024
    height: int = 1024
    steps: int | None = None
    seed: int | None = None
    reference_images: list[str] = field(default_factory=list)
    output_format: str = "png"


class ImageProvider:
    name: str = "base"

    async def generate_image(self, request: ImageGenerationRequest) -> dict[str, Any]:
        raise NotImplementedError

    async def edit_image(self, image_path: str, prompt: str, options: dict | None = None) -> dict[str, Any]:
        raise NotImplementedError

    def list_models(self) -> list[str]:
        return []

    def get_status(self) -> dict[str, Any]:
        return {"provider": self.name, "configured": False}


class ComfyUIProvider(ImageProvider):
    name = "comfyui"

    def __init__(self, base_url: str = "") -> None:
        self.base_url = base_url.rstrip("/")

    def get_status(self) -> dict[str, Any]:
        return {"provider": self.name, "configured": bool(self.base_url), "base_url": self.base_url or None}

    async def generate_image(self, request: ImageGenerationRequest) -> dict[str, Any]:
        if not self.base_url:
            return {
                "ok": False,
                "error": "image generation provider not configured — set XYLE_COMFYUI_BASE_URL",
            }
        from app.config import settings
        from app.providers.image.comfyui_client import generate_comfyui_image

        try:
            return await generate_comfyui_image(
                base_url=self.base_url,
                prompt=request.prompt,
                negative_prompt=request.negative_prompt or "",
                width=request.width,
                height=request.height,
                steps=request.steps or 20,
                seed=request.seed,
                checkpoint=getattr(settings, "comfyui_checkpoint", ""),
            )
        except Exception as exc:
            return {"ok": False, "error": f"ComfyUI generation failed: {exc}", "provider": self.name}


class HuggingFaceImageProvider(ImageProvider):
    name = "huggingface"

    def __init__(self, base_url: str = "") -> None:
        self.base_url = base_url

    async def generate_image(self, request: ImageGenerationRequest) -> dict[str, Any]:
        return {"ok": False, "error": "HuggingFace image provider not configured", "provider": self.name}


class DiffusersProvider(ImageProvider):
    name = "diffusers"

    async def generate_image(self, request: ImageGenerationRequest) -> dict[str, Any]:
        return {"ok": False, "error": "Diffusers provider not configured", "provider": self.name}


class OpenAIImageProvider(ImageProvider):
    name = "openai-compatible"

    async def generate_image(self, request: ImageGenerationRequest) -> dict[str, Any]:
        return {"ok": False, "error": "OpenAI image provider not configured", "provider": self.name}


class MockImageProvider(ImageProvider):
    """Development mock — returns bundled placeholder image, clearly labeled."""

    name = "mockimage"

    def __init__(self) -> None:
        self.sample_path = Path(__file__).resolve().parents[2] / "assets" / "images" / "sample.png"

    def get_status(self) -> dict[str, Any]:
        return {
            "provider": self.name,
            "configured": True,
            "mode": "mock",
            "note": "Returns bundled sample.png for UI/dev testing — not real generation",
        }

    async def generate_image(self, request: ImageGenerationRequest) -> dict[str, Any]:
        if not self.sample_path.exists():
            return {"ok": False, "error": f"Mock sample image missing at {self.sample_path}"}
        return {
            "ok": True,
            "mock": True,
            "provider": self.name,
            "path": str(self.sample_path),
            "source_prompt": request.prompt,
            "message": "MOCK MODE: Using bundled sample.png — not a real image generation.",
            "metadata": {
                "width": request.width,
                "height": request.height,
                "mock": True,
                "prompt": request.prompt,
            },
        }


def get_image_provider(name: str | None = None, *, allow_mock_fallback: bool | None = None) -> tuple[ImageProvider, bool]:
    from app.config import settings

    if allow_mock_fallback is None:
        allow_mock_fallback = settings.allow_mock_image

    provider = (name or "comfyui").lower()
    if provider == "mockimage":
        return MockImageProvider(), True
    if provider == "comfyui":
        prov = ComfyUIProvider(getattr(settings, "comfyui_base_url", ""))
        if not prov.get_status()["configured"] and allow_mock_fallback:
            return MockImageProvider(), True
        return prov, False
    if provider == "huggingface":
        prov = HuggingFaceImageProvider(getattr(settings, "huggingface_base_url", ""))
        if not prov.get_status()["configured"] and allow_mock_fallback:
            return MockImageProvider(), True
        return prov, False
    if provider == "diffusers":
        if allow_mock_fallback:
            return MockImageProvider(), True
        return DiffusersProvider(), False
    if provider in {"openai-compatible", "openai"}:
        if allow_mock_fallback:
            return MockImageProvider(), True
        return OpenAIImageProvider(), False
    raise ValueError(f"Unknown image provider: {provider}")


def get_image_provider_legacy(name: str | None = None) -> ImageProvider:
    provider, _ = get_image_provider(name, allow_mock_fallback=True)
    return provider
