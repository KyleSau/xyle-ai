"""
Xyle response-quality pipeline.

Wraps a (possibly small) local model in an intelligent answer pipeline:
private planning -> draft -> quality gate -> critique -> revision.

Key principles:
- Do not rely on the raw model being brilliant in one shot.
- Use private planning/critique internally; never expose hidden chain-of-thought.
- Bounded loops only (1-2 revision passes max). Never loop forever.
- Deterministic quality gate decides when revision is worth the latency.

The pipeline operates on a fully-built message list (system + history + user) and
returns the clean final answer plus structured (non-secret) metadata for the debug
panel and eval harness.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from app.generation.config import build_generation_config
from app.llm import prompts
from app.llm.quality_gate import QualityGateResult, evaluate_quality
from app.providers.base import ModelProvider
from app.research.llm import extract_json

StatusCallback = Callable[[str], Awaitable[None] | None]


# Pipeline modes (Part 1 of spec)
PIPELINE_MODES = [
    "fast",
    "normal",
    "detailed",
    "deep_reasoning",
    "research",
    "coding",
    "troubleshooting",
    "recipe",
    "tutor",
]


@dataclass
class DeliberationSettings:
    enable_private_planning: bool = False
    enable_self_critique: bool = False
    enable_revision_pass: bool = False
    enable_quality_gate: bool = True
    max_reasoning_passes: int = 1
    answer_budget: str = "normal"  # fast | normal | deep

    def to_dict(self) -> dict:
        return {
            "enable_private_planning": self.enable_private_planning,
            "enable_self_critique": self.enable_self_critique,
            "enable_revision_pass": self.enable_revision_pass,
            "enable_quality_gate": self.enable_quality_gate,
            "max_reasoning_passes": self.max_reasoning_passes,
            "answer_budget": self.answer_budget,
        }


def settings_for_mode(pipeline_mode: str) -> DeliberationSettings:
    """Default deliberation settings per pipeline mode (Part 8 of spec)."""
    mode = pipeline_mode or "normal"
    if mode == "fast":
        return DeliberationSettings(False, False, False, enable_quality_gate=False, max_reasoning_passes=0, answer_budget="fast")
    if mode == "normal":
        return DeliberationSettings(False, False, False, enable_quality_gate=True, max_reasoning_passes=0, answer_budget="normal")
    if mode == "deep_reasoning":
        return DeliberationSettings(True, True, True, enable_quality_gate=True, max_reasoning_passes=2, answer_budget="deep")
    if mode in {"research", "coding", "troubleshooting", "recipe", "tutor", "detailed"}:
        return DeliberationSettings(True, True, True, enable_quality_gate=True, max_reasoning_passes=1, answer_budget="deep")
    return DeliberationSettings(True, True, True, enable_quality_gate=True, max_reasoning_passes=1, answer_budget="normal")


@dataclass
class PipelineResult:
    final_answer: str = ""
    pipeline_mode: str = "normal"
    settings: dict = field(default_factory=dict)
    stages: list[str] = field(default_factory=list)
    plan: str = ""  # private — for debug panel only, never shown verbatim in chat
    critique: dict = field(default_factory=dict)
    quality: dict = field(default_factory=dict)
    passes: int = 0
    revised: bool = False
    generation: dict = field(default_factory=dict)
    latency_ms: float = 0.0

    def to_dict(self) -> dict:
        return {
            "pipeline_mode": self.pipeline_mode,
            "settings": self.settings,
            "stages": self.stages,
            "critique": self.critique,
            "quality": self.quality,
            "passes": self.passes,
            "revised": self.revised,
            "generation": self.generation,
            "latency_ms": round(self.latency_ms, 1),
            # plan intentionally omitted from default dict; surfaced only via debug.
        }

    def debug_dict(self) -> dict:
        d = self.to_dict()
        d["plan"] = self.plan
        return d


async def _emit(cb: StatusCallback | None, message: str) -> None:
    if cb is None:
        return
    res = cb(message)
    if hasattr(res, "__await__"):
        await res  # type: ignore[func-returns-value]


async def make_plan(
    provider: ModelProvider,
    *,
    base_messages: list[dict[str, str]],
    user_message: str,
    model: str | None,
    temperature: float | None = None,
) -> str:
    """Produce a compact private answer plan. Not shown to the user."""
    gen = build_generation_config(response_depth="balanced", temperature=temperature if temperature is not None else 0.4, stream=False)
    gen.max_output_tokens = 700
    plan_messages = list(base_messages[:-1]) + [
        {"role": "system", "content": prompts.PLANNING_PROMPT},
        {"role": "user", "content": prompts.build_plan_user_prompt(user_message)},
    ]
    text, _ = await provider.complete(plan_messages, model=model, gen_config=gen)
    return text.strip()


def build_final_messages(base_messages: list[dict[str, str]], user_message: str, plan: str) -> list[dict[str, str]]:
    """Replace the final user turn with a plan-guided final-answer instruction."""
    if not plan:
        return list(base_messages)
    return list(base_messages[:-1]) + [
        {"role": "user", "content": prompts.build_final_from_plan_prompt(user_message, plan)}
    ]


async def critique_draft(
    provider: ModelProvider,
    *,
    user_message: str,
    draft: str,
    model: str | None,
) -> dict:
    """Run a private critique. Returns {score, problems, required_improvements}."""
    gen = build_generation_config(response_depth="balanced", temperature=0.2, stream=False)
    gen.max_output_tokens = 600
    messages = [
        {"role": "system", "content": prompts.CRITIQUE_PROMPT},
        {"role": "user", "content": prompts.build_critique_user_prompt(user_message, draft)},
    ]
    text, _ = await provider.complete(messages, model=model, gen_config=gen)
    try:
        data = extract_json(text)
        if not isinstance(data, dict):
            raise ValueError("critique not an object")
    except Exception:
        return {"score": 5, "problems": [], "required_improvements": [], "parse_error": True}
    return {
        "score": data.get("score", 5),
        "problems": [str(p) for p in (data.get("problems") or [])][:10],
        "required_improvements": [str(i) for i in (data.get("required_improvements") or [])][:10],
    }


async def revise_draft(
    provider: ModelProvider,
    *,
    user_message: str,
    draft: str,
    problems: list[str],
    improvements: list[str],
    model: str | None,
    response_depth: str,
    temperature: float | None = None,
):
    """Produce an improved final answer. Returns (text, GenerationMetadata)."""
    gen = build_generation_config(response_depth=response_depth, temperature=temperature, stream=False)
    messages = [
        {"role": "system", "content": prompts.REVISION_PROMPT},
        {"role": "user", "content": prompts.build_revision_user_prompt(user_message, draft, problems, improvements)},
    ]
    return await provider.complete(messages, model=model, gen_config=gen)


async def deliberate(
    provider: ModelProvider,
    *,
    base_messages: list[dict[str, str]],
    user_message: str,
    response_depth: str = "detailed",
    response_mode: str = "general",
    pipeline_mode: str = "detailed",
    model: str | None = None,
    temperature: float | None = None,
    settings: DeliberationSettings | None = None,
    web_used: bool = False,
    has_citations: bool = False,
    required_keywords: list[str] | None = None,
    on_status: StatusCallback | None = None,
) -> PipelineResult:
    """
    Run the full non-streaming response pipeline and return the clean final answer
    plus metadata. Used by the non-stream chat path and the eval harness.
    """
    settings = settings or settings_for_mode(pipeline_mode)
    started = time.perf_counter()
    result = PipelineResult(pipeline_mode=pipeline_mode, settings=settings.to_dict())

    # 1. Private planning (optional).
    plan = ""
    if settings.enable_private_planning:
        await _emit(on_status, "Planning answer…")
        try:
            plan = await make_plan(
                provider, base_messages=base_messages, user_message=user_message,
                model=model, temperature=temperature,
            )
            result.plan = plan
            result.stages.append("plan")
        except Exception:
            plan = ""

    # 2. Draft.
    final_messages = build_final_messages(base_messages, user_message, plan)
    gen = build_generation_config(response_depth=response_depth, temperature=temperature, stream=False)
    draft, gen_meta = await provider.complete(final_messages, model=model, gen_config=gen)
    draft = draft if isinstance(draft, str) else ""
    result.stages.append("draft")

    best = draft
    best_meta = gen_meta

    # 3. Quality gate (optional).
    gate = None
    if settings.enable_quality_gate:
        gate = evaluate_quality(
            best,
            response_depth=response_depth,
            response_mode=response_mode,
            pipeline_mode=pipeline_mode,
            user_message=user_message,
            finish_reason=getattr(gen_meta, "finish_reason", None),
            required_keywords=required_keywords,
            web_used=web_used,
            has_citations=has_citations,
        )
        result.stages.append("quality_gate")

    # 4. Critique + revision loop (bounded).
    passes = 0
    if settings.enable_revision_pass and settings.max_reasoning_passes > 0:
        while passes < settings.max_reasoning_passes:
            needs_work = gate is None or not gate.passed
            if gate is not None and gate.passed:
                break

            problems: list[str] = list(gate.problems) if gate else []
            improvements: list[str] = list(gate.required_improvements) if gate else []

            if settings.enable_self_critique:
                await _emit(on_status, "Checking answer…")
                crit = await critique_draft(provider, user_message=user_message, draft=best, model=model)
                result.critique = crit
                result.stages.append("critique")
                problems = (crit.get("problems") or []) + problems
                improvements = (crit.get("required_improvements") or []) + improvements
                # If the model critique says it's already great and the gate also
                # has no hard problems, stop.
                if not problems and not improvements:
                    break

            await _emit(on_status, "Improving answer…")
            revised, revised_meta = await revise_draft(
                provider, user_message=user_message, draft=best,
                problems=problems, improvements=improvements, model=model,
                response_depth=response_depth, temperature=temperature,
            )
            revised = revised if isinstance(revised, str) else ""
            result.stages.append("revision")
            passes += 1

            # Re-gate; keep the revision only if it is at least as good.
            new_gate = evaluate_quality(
                revised,
                response_depth=response_depth,
                response_mode=response_mode,
                pipeline_mode=pipeline_mode,
                user_message=user_message,
                finish_reason=getattr(revised_meta, "finish_reason", None),
                required_keywords=required_keywords,
                web_used=web_used,
                has_citations=has_citations,
            )
            if revised and (gate is None or new_gate.score >= gate.score):
                best = revised
                best_meta = revised_meta
                gate = new_gate
                result.revised = True
            if gate is not None and gate.passed:
                break

    result.passes = passes

    # Finalize metadata.
    if best_meta is not None:
        best_meta.response_depth = response_depth
        best_meta.response_mode = response_mode
        best_meta.char_count = len(best)
        result.generation = best_meta.to_dict()
    if gate is not None:
        result.quality = gate.to_dict()
    result.final_answer = best
    result.latency_ms = (time.perf_counter() - started) * 1000
    return result
