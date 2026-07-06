from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Any

import yaml

from app.config import settings
from app.providers.base import ModelProvider, get_provider


class ModelRole(str, Enum):
    CHAT = "chat"
    REASONING = "reasoning"
    SUMMARIZATION = "summarization"
    CLASSIFICATION = "classification"
    EMBEDDING = "embedding"
    RERANKING = "reranking"
    VISION = "vision"
    IMAGE_GENERATION = "image_generation"
    VIDEO_GENERATION = "video_generation"
    CODE = "code"


class ProviderNotConfiguredError(Exception):
    def __init__(self, role: str, provider: str, reason: str) -> None:
        self.role = role
        self.provider = provider
        self.reason = reason
        super().__init__(f"{role}: provider '{provider}' not configured — {reason}")


class ModelRouter:
    """Route requests to providers by role, not hardcoded provider names."""

    CHAT_PROVIDERS = {"exile-ai", "exileai", "exile", "ollama", "openai-compatible", "openai"}
    IMAGE_PROVIDERS = {"comfyui", "huggingface", "diffusers", "openai-compatible", "openai"}
    VIDEO_PROVIDERS = {"comfyui", "huggingface", "replicate"}
    LOCAL_PROVIDERS = {"local", "placeholder"}

    def __init__(self, config_path: Path | None = None) -> None:
        path = config_path or self._default_config_path()
        with path.open(encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or {}
        self.models: dict[str, dict[str, str]] = data.get("models") or {}
        self.providers: dict[str, dict[str, Any]] = data.get("providers") or {}

    @staticmethod
    def _default_config_path() -> Path:
        env_path = getattr(settings, "models_config_path", "") or ""
        if env_path:
            return Path(env_path)
        return Path(__file__).resolve().parents[2] / "config" / "models.yaml"

    def get_route(self, role: ModelRole | str) -> dict[str, str]:
        key = role.value if isinstance(role, ModelRole) else str(role)
        route = self.models.get(key)
        if not route:
            raise ProviderNotConfiguredError(key, "unknown", f"no route defined for role '{key}'")
        return {"provider": route.get("provider", ""), "model": route.get("model", "default")}

    def resolve_model_name(self, route_model: str, override: str | None = None) -> str:
        if override:
            return override
        if route_model in {"default", "", None}:
            return settings.model
        return route_model

    def get_chat_provider(self, role: ModelRole | str = ModelRole.CHAT, *, model: str | None = None) -> tuple[ModelProvider, str]:
        route = self.get_route(role)
        provider_name = route["provider"].lower()
        if provider_name in self.LOCAL_PROVIDERS and role in {ModelRole.EMBEDDING, ModelRole.RERANKING}:
            raise ProviderNotConfiguredError(
                str(role),
                provider_name,
                "local embedding/reranking uses dedicated services, not chat provider",
            )
        if provider_name in self.IMAGE_PROVIDERS or provider_name in self.VIDEO_PROVIDERS:
            raise ProviderNotConfiguredError(
                str(role),
                provider_name,
                "use ImageProvider or VideoProvider for generation roles",
            )
        if provider_name == "openai-compatible" and not settings.openai_base_url:
            raise ProviderNotConfiguredError(provider_name, provider_name, "set XYLE_OPENAI_BASE_URL")
        resolved = self.resolve_model_name(route["model"], model)
        return get_provider(provider_name), resolved

    def assert_provider_configured(self, role: ModelRole | str) -> dict[str, str]:
        route = self.get_route(role)
        provider_name = route["provider"].lower()
        if provider_name == "comfyui" and not getattr(settings, "comfyui_base_url", ""):
            raise ProviderNotConfiguredError(str(role), provider_name, "set XYLE_COMFYUI_BASE_URL")
        if provider_name == "replicate" and not getattr(settings, "replicate_base_url", ""):
            raise ProviderNotConfiguredError(str(role), provider_name, "set XYLE_REPLICATE_BASE_URL")
        if provider_name == "huggingface" and not getattr(settings, "huggingface_base_url", ""):
            raise ProviderNotConfiguredError(str(role), provider_name, "set XYLE_HUGGINGFACE_BASE_URL")
        if provider_name in self.LOCAL_PROVIDERS and route["model"] == "placeholder":
            raise ProviderNotConfiguredError(str(role), provider_name, "placeholder model — configure a real model")
        return route
