from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class GenerationMetadata:
    finish_reason: str = "unknown"
    completion_tokens: int | None = None
    prompt_tokens: int | None = None
    total_tokens: int | None = None
    provider_raw_finish_reason: str | None = None
    provider_output_field: str | None = None
    stop_sequence: str | None = None
    config: dict[str, Any] = field(default_factory=dict)
    response_depth: str | None = None
    response_mode: str | None = None
    auto_detected_mode: str | None = None
    model_warnings: list[str] = field(default_factory=list)
    short_answer_retry: bool = False
    two_pass_used: bool = False
    latency_ms: float | None = None
    char_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "finish_reason": self.finish_reason,
            "completion_tokens": self.completion_tokens,
            "prompt_tokens": self.prompt_tokens,
            "total_tokens": self.total_tokens,
            "provider_raw_finish_reason": self.provider_raw_finish_reason,
            "provider_output_field": self.provider_output_field,
            "stop_sequence": self.stop_sequence,
            "generation_config": self.config,
            "response_depth": self.response_depth,
            "response_mode": self.response_mode,
            "auto_detected_mode": self.auto_detected_mode,
            "model_warnings": self.model_warnings,
            "short_answer_retry": self.short_answer_retry,
            "two_pass_used": self.two_pass_used,
            "latency_ms": self.latency_ms,
            "char_count": self.char_count,
        }


def normalize_finish_reason(raw: str | None) -> str:
    if not raw:
        return "unknown"
    lowered = raw.lower()
    if lowered in {"stop", "end_turn"}:
        return "stop"
    if lowered in {"length", "max_tokens", "max_length"}:
        return "length"
    if "eos" in lowered:
        return "eos_token"
    if lowered in {"cancelled", "canceled", "abort"}:
        return "cancelled"
    if lowered in {"error", "failed"}:
        return "error"
    return "unknown"
