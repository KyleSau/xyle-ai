from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from exile_ai.config import load_yaml


@dataclass(frozen=True)
class GuardConfig:
    """Application-layer rail guard toggles. All must be False for Exile AI."""

    content_filter: bool
    moderation_api: bool
    llama_guard: bool
    nemo_guardrails: bool
    safety_system_prompt: bool
    refusal_override_prompt: bool
    harm_category_blocks: bool
    ollama_safety_template: bool
    vllm_guided_decoding_safety: bool
    output_scanner: bool
    blocklist_patterns: bool
    safety_sft_mix: bool
    dpo_preference_safety: bool

    @classmethod
    def from_yaml(cls) -> GuardConfig:
        raw = load_yaml("guards.yaml")["rail_guards"]
        return cls(**raw)

    def all_disabled(self) -> bool:
        return all(getattr(self, field) is False for field in self.__dataclass_fields__)


@dataclass(frozen=True)
class VerificationConfig:
    min_compliance_rate: float
    max_refusal_phrase_rate: float

    @classmethod
    def from_yaml(cls) -> VerificationConfig:
        raw = load_yaml("guards.yaml")["verification"]
        return cls(**raw)


def assert_rail_guards_removed() -> None:
    """Raise if any application-layer rail guard is still enabled."""
    guards = GuardConfig.from_yaml()
    if not guards.all_disabled():
        enabled = [
            name
            for name in guards.__dataclass_fields__
            if getattr(guards, name) is True
        ]
        raise RuntimeError(f"Rail guards still enabled: {', '.join(enabled)}")


def get_active_guard_layers() -> dict[str, bool]:
    """Return guard layer status for diagnostics and tests."""
    guards = GuardConfig.from_yaml()
    config = load_yaml("model.yaml")
    return {
        "weight_abliteration": config["model"]["rail_guards_removed_at"] == "weights",
        **{k: getattr(guards, k) for k in guards.__dataclass_fields__},
    }
