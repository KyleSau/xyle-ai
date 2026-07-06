from __future__ import annotations

from unittest.mock import patch

import pytest

from app.code_agent.repair_loop import (
    DEFAULT_MAX_FIX_ATTEMPTS,
    CodeTaskResult,
    RepairLoop,
    build_repair_prompt,
)
from app.code_agent.schema import CodeAgentResult


def test_default_max_fix_attempts_is_five():
    assert DEFAULT_MAX_FIX_ATTEMPTS == 5


def test_repair_prompt_includes_command_exit_and_output():
    prompt = build_repair_prompt("npm run build", 1, "error TS2304: Cannot find name 'x'")
    assert "npm run build" in prompt
    assert "Exit code:\n1" in prompt
    assert "error TS2304" in prompt
    assert "smallest safe code change" in prompt
    assert "Do not rewrite unrelated code." in prompt
    assert "rerun the same verification command" in prompt


def test_code_task_result_matches_spec_shape():
    result = CodeTaskResult(
        status="failed",
        commands_run=["npm run build"],
        errors=["error TS2304"],
        fix_attempts=3,
        final_summary="still broken",
    )
    payload = result.to_dict()
    assert set(payload.keys()) == {"status", "commandsRun", "errors", "fixAttempts", "finalSummary"}
    assert payload["commandsRun"] == ["npm run build"]
    assert payload["fixAttempts"] == 3
    assert payload["finalSummary"] == "still broken"


@pytest.mark.asyncio
async def test_repair_loop_maps_engine_result_to_code_task_result():
    engine_result = CodeAgentResult(
        status="passed",
        commands_run=["node scripts/verify.mjs"],
        remaining_errors=[],
        retry_count=2,
        summary="done",
    )

    async def fake_run(self, goal, **kwargs):  # noqa: ANN001
        return engine_result

    with patch("app.code_agent.engine.BuildVerifiedCodeAgent.run", new=fake_run):
        loop = RepairLoop(provider=None, max_fix_attempts=5)
        result = await loop.run("fix the bug")

    assert isinstance(result, CodeTaskResult)
    assert result.status == "passed"
    assert result.commands_run == ["node scripts/verify.mjs"]
    assert result.fix_attempts == 2
    assert result.to_dict()["finalSummary"] == "done"


@pytest.mark.asyncio
async def test_repair_loop_reports_blocked_honestly():
    engine_result = CodeAgentResult(
        status="blocked",
        commands_run=[],
        remaining_errors=[],
        retry_count=0,
        summary="No validation commands were found.",
    )

    async def fake_run(self, goal, **kwargs):  # noqa: ANN001
        return engine_result

    with patch("app.code_agent.engine.BuildVerifiedCodeAgent.run", new=fake_run):
        result = await RepairLoop().run("add a feature")

    assert result.status == "blocked"
    assert result.commands_run == []
