from __future__ import annotations

import pytest

from app.eval.quality import deterministic_score
from app.generation.metadata import GenerationMetadata
from app.llm.quality_gate import evaluate_quality
from app.llm.response_pipeline import deliberate, settings_for_mode
from app.llm.task_router import classify_task

LONG_ANSWER = (
    "# Overview\n\n"
    "Here is a thorough, structured answer.\n\n"
    "## Steps\n"
    + "\n".join(f"- Step {i}: do the thing carefully and verify it works as expected." for i in range(1, 25))
    + "\n\n## Example\n\nFor instance, you can run the command and check the output.\n\n"
    "## Common mistakes\n\n- Forgetting to set the value.\n- Using the wrong format.\n"
    + ("More detail. " * 80)
)
SHORT_ANSWER = "Just do it."


def _meta() -> GenerationMetadata:
    return GenerationMetadata(finish_reason="stop", completion_tokens=200)


class FakeProvider:
    name = "exile-ai"

    def __init__(self, draft: str):
        self.draft = draft
        self.calls: list[str] = []

    async def complete(self, messages, *, model=None, gen_config=None):
        system = messages[0]["content"] if messages else ""
        self.calls.append(system[:30])
        if system.startswith("You are planning"):
            return "PLAN: intro; steps; example; mistakes", _meta()
        if system.startswith("You are reviewing a DRAFT"):
            return '{"score": 4, "problems": ["too short"], "required_improvements": ["add steps"]}', _meta()
        if system.startswith("Revise the draft"):
            return LONG_ANSWER, _meta()
        return self.draft, _meta()


def test_classify_recipe():
    c = classify_task("Give me a grilled chicken recipe with marinade amounts")
    assert c.task_type == "recipe"
    assert c.response_mode == "recipe"


def test_classify_debugging():
    c = classify_task("debug why my error keeps happening, it's not working")
    assert c.task_type == "debugging"
    assert c.pipeline_mode == "troubleshooting"


def test_classify_trivial_is_fast():
    c = classify_task("hi")
    assert c.pipeline_mode == "fast"
    assert c.suggested_depth == "concise"


def test_quality_gate_short_fails():
    res = evaluate_quality(
        SHORT_ANSWER, response_depth="detailed", pipeline_mode="detailed", user_message="how to build x"
    )
    assert not res.passed
    assert res.score < 7


def test_quality_gate_long_passes():
    res = evaluate_quality(
        LONG_ANSWER, response_depth="detailed", pipeline_mode="detailed", user_message="how to build x"
    )
    assert res.passed
    assert res.score >= 7


def test_settings_for_mode_defaults():
    assert settings_for_mode("fast").enable_quality_gate is False
    assert settings_for_mode("deep_reasoning").max_reasoning_passes == 2
    assert settings_for_mode("detailed").enable_revision_pass is True


@pytest.mark.asyncio
async def test_deliberate_revises_short_draft():
    provider = FakeProvider(draft=SHORT_ANSWER)
    base_messages = [
        {"role": "system", "content": "You are Xyle."},
        {"role": "user", "content": "Explain how to build a thing in detail."},
    ]
    result = await deliberate(
        provider,
        base_messages=base_messages,
        user_message="Explain how to build a thing in detail.",
        response_depth="detailed",
        response_mode="general",
        pipeline_mode="detailed",
    )
    assert "plan" in result.stages
    assert "draft" in result.stages
    assert "revision" in result.stages
    assert result.revised is True
    assert result.final_answer == LONG_ANSWER
    assert result.quality.get("passed") is True


@pytest.mark.asyncio
async def test_deliberate_keeps_good_draft():
    provider = FakeProvider(draft=LONG_ANSWER)
    base_messages = [
        {"role": "system", "content": "You are Xyle."},
        {"role": "user", "content": "Explain how to build a thing in detail."},
    ]
    result = await deliberate(
        provider,
        base_messages=base_messages,
        user_message="Explain how to build a thing in detail.",
        response_depth="detailed",
        response_mode="general",
        pipeline_mode="detailed",
    )
    assert result.final_answer == LONG_ANSWER
    assert result.revised is False


def test_deterministic_score_components():
    spec = {
        "id": "t",
        "expected_min_chars": 100,
        "required_keywords": ["alpha", "beta"],
        "required_sections": ["intro"],
        "expected_depth": "detailed",
    }
    good = "# Intro\n\n- alpha and beta covered here. " + ("detail " * 40)
    res = deterministic_score(spec, good, "stop")
    assert res["passed"] is True
    assert res["score"] > 70

    bad = deterministic_score(spec, "alpha only", "length")
    assert bad["passed"] is False
    assert any("missing_keywords" in r for r in bad["failure_reasons"])
