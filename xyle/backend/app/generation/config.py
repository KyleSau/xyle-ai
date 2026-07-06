from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class XyleGenerationConfig:
    """Internal generation config — mapped per provider in map_generation_config()."""

    max_output_tokens: int = 2048
    temperature: float = 0.6
    top_p: float = 0.9
    top_k: int | None = None
    min_p: float | None = None
    repeat_penalty: float | None = 1.1
    frequency_penalty: float | None = None
    presence_penalty: float | None = None
    stop: list[str] = field(default_factory=list)
    stream: bool = True
    enable_thinking: bool = False
    # Structured-output constraint. For Ollama this is passed as the top-level
    # `format` field: either the string "json" or a JSON Schema dict. Forces the
    # model to emit valid JSON (critical for small local models generating code).
    response_format: Any | None = None

    def to_debug_dict(self) -> dict[str, Any]:
        return {
            "max_output_tokens": self.max_output_tokens,
            "temperature": self.temperature,
            "top_p": self.top_p,
            "top_k": self.top_k,
            "min_p": self.min_p,
            "repeat_penalty": self.repeat_penalty,
            "frequency_penalty": self.frequency_penalty,
            "presence_penalty": self.presence_penalty,
            "stop": self.stop,
            "stream": self.stream,
            "enable_thinking": self.enable_thinking,
        }


@dataclass
class ProviderCapabilities:
    supports_native_chat: bool = True
    requires_chat_template: bool = False
    chat_template_name: str | None = None
    output_token_field: str = "num_predict"


PROVIDER_CAPS: dict[str, ProviderCapabilities] = {
    "exile-ai": ProviderCapabilities(output_token_field="num_predict"),
    "ollama": ProviderCapabilities(output_token_field="num_predict"),
    "openai-compatible": ProviderCapabilities(output_token_field="max_tokens"),
}


def depth_to_max_tokens(depth: str) -> int:
    return {
        "concise": 1024,
        "balanced": 2048,
        "detailed": 3072,
        "deep_dive": 4096,
    }.get(depth, 3072)


def build_generation_config(
    *,
    response_depth: str = "detailed",
    temperature: float | None = None,
    stream: bool = True,
    stop: list[str] | None = None,
    enable_thinking: bool = False,
) -> XyleGenerationConfig:
    """Build generation config from request settings. Defaults favor fuller answers."""
    return XyleGenerationConfig(
        max_output_tokens=depth_to_max_tokens(response_depth),
        temperature=temperature if temperature is not None else 0.6,
        top_p=0.9,
        repeat_penalty=1.1,
        stop=stop or [],
        stream=stream,
        enable_thinking=enable_thinking,
    )


def map_generation_config(provider_name: str, config: XyleGenerationConfig) -> tuple[dict[str, Any], str]:
    """
    Map XyleGenerationConfig to provider-specific request fields.
    Returns (extra_fields, output_token_field_name).
    """
    name = provider_name.lower()
    caps = PROVIDER_CAPS.get(name, ProviderCapabilities())

    if name in {"exile-ai", "ollama", "exile", "exileai"}:
        options: dict[str, Any] = {
            "temperature": config.temperature,
            "num_predict": config.max_output_tokens,
            "top_p": config.top_p,
        }
        if config.top_k is not None:
            options["top_k"] = config.top_k
        if config.min_p is not None:
            options["min_p"] = config.min_p
        if config.repeat_penalty is not None:
            options["repeat_penalty"] = config.repeat_penalty
        if config.stop:
            options["stop"] = config.stop
        return {"options": options}, "num_predict"

    if name in {"openai-compatible", "openai"}:
        payload: dict[str, Any] = {
            "temperature": config.temperature,
            "max_tokens": config.max_output_tokens,
            "top_p": config.top_p,
        }
        if config.frequency_penalty is not None:
            payload["frequency_penalty"] = config.frequency_penalty
        if config.presence_penalty is not None:
            payload["presence_penalty"] = config.presence_penalty
        if config.stop:
            payload["stop"] = config.stop
        return payload, "max_tokens"

    return {
        "temperature": config.temperature,
        "max_tokens": config.max_output_tokens,
    }, "max_tokens"


def check_model_variant(model: str) -> list[str]:
    """Return warning strings if model looks like a base (non-instruct) variant."""
    lowered = model.lower()
    warnings: list[str] = []
    if any(k in lowered for k in ("base", "pretrained", "raw")) and not any(
        k in lowered for k in ("instruct", "chat", "coder")
    ):
        warnings.append(
            "You may be using a base model. Base models often produce short or autocomplete-like responses. "
            "Use an instruct/chat model for assistant behavior."
        )
    return warnings
