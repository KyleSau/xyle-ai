from __future__ import annotations

import json
from unittest.mock import patch

from app.code_agent.commands import CommandRunResult
from app.code_agent.validator import discover_verify_runner
from app.code_agent.verification import run_verification


def _node_project(tmp_path):
    (tmp_path / "package.json").write_text(
        json.dumps({"scripts": {"typecheck": "tsc --noEmit"}}),
        encoding="utf-8",
    )
    return tmp_path


def test_no_commands_reports_blocked(tmp_path):
    (tmp_path / "README.md").write_text("# empty\n", encoding="utf-8")
    report = run_verification(tmp_path)
    assert report.no_commands is True
    assert report.passed is False
    assert "no verification command" in report.dod_summary().lower()


def test_runs_discovered_commands_and_records_duration(tmp_path):
    proj = _node_project(tmp_path)
    ok = CommandRunResult("npm run typecheck", True, 0, "tsc ok", "", duration_ms=12.0)
    with patch("app.code_agent.verification.run_command", return_value=ok):
        report = run_verification(proj)
    assert report.passed is True
    assert report.results[0].duration_ms == 12.0
    assert "passed" in report.dod_summary()


def test_failed_command_collects_errors(tmp_path):
    proj = _node_project(tmp_path)
    fail = CommandRunResult("npm run typecheck", True, 1, "", "error TS2304: Cannot find name 'x'")
    with patch("app.code_agent.verification.run_command", return_value=fail):
        report = run_verification(proj)
    assert report.passed is False
    assert any("TS2304" in e for e in report.errors)
    assert "failed" in report.dod_summary()


def test_blocked_command_marked_unavailable(tmp_path):
    proj = _node_project(tmp_path)
    blocked = CommandRunResult("npm run typecheck", False, None, "", "", blocked_reason="Command not in allowlist")
    with patch("app.code_agent.verification.run_command", return_value=blocked):
        report = run_verification(proj)
    assert report.passed is False
    assert report.results[0].unavailable is True


def test_detects_verify_runner(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "verify.mjs").write_text("// runner\n", encoding="utf-8")
    cmd, inspected = discover_verify_runner(tmp_path)
    assert cmd == "node scripts/verify.mjs"
    assert inspected == "scripts/verify.mjs"


def test_verify_runner_preferred_over_per_project(tmp_path):
    # Even with a package.json present, the unified runner wins.
    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"verify": "node scripts/verify.mjs"}}), encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "verify.mjs").write_text("// runner\n", encoding="utf-8")
    ok = CommandRunResult("node scripts/verify.mjs", True, 0, "all passed", "", duration_ms=5.0)
    with patch("app.code_agent.verification.run_command", return_value=ok) as run:
        report = run_verification(tmp_path)
    assert report.project_type == "verify-runner"
    assert run.call_args[0][0] == "node scripts/verify.mjs"
    assert report.passed is True
