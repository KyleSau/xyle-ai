"""Reusable, framework-aware verification runner.

This wraps command discovery + execution into a single call that any caller (the
build-verified code agent, a CLI, a future job) can use to answer one question
honestly: *did the project's checks actually pass?*

It captures per-command pass/fail, exit code, duration, and truncated output so
the UI can render a build-status panel and the final answer can include a
"Definition of Done" verification section.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.code_agent.commands import run_command
from app.code_agent.schema import ValidationResult
from app.code_agent.validator import discover_validation_commands, parse_errors
from app.config import settings


@dataclass
class VerificationReport:
    passed: bool
    project_type: str
    results: list[ValidationResult] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    config_files: list[str] = field(default_factory=list)
    no_commands: bool = False

    def to_results_dicts(self) -> list[dict[str, Any]]:
        return [r.to_dict() for r in self.results]

    def dod_summary(self) -> str:
        """Render a "Definition of Done" verification block for the final answer.

        Always reflects what actually ran — passes, fails, and skipped checks
        with the reason. Never asserts success that wasn't observed.
        """
        if self.no_commands:
            return (
                "Verification:\n"
                "- (none): no verification command found — could not confirm the build. "
                "Add scripts to package.json/pyproject.toml or a scripts/verify.mjs runner."
            )
        lines = ["Verification:"]
        for r in self.results:
            if r.skipped or r.unavailable:
                state = "skipped"
                reason = f" ({r.output_summary})" if r.output_summary else ""
            else:
                state = "passed" if r.passed else "failed"
                reason = ""
            secs = f" [{r.duration_ms / 1000:.1f}s]" if r.duration_ms else ""
            lines.append(f"- {r.command}: {state}{reason}{secs}")
        return "\n".join(lines)


def run_verification(
    root: Path | str | None = None,
    *,
    commands: list[str] | None = None,
    timeout: int | None = None,
) -> VerificationReport:
    """Run the project's verification commands and return a structured report.

    Args:
        root: project root to verify (defaults to the configured workspace root).
        commands: explicit commands to run; if omitted they are auto-discovered.
        timeout: per-command timeout in seconds.
    """
    root_path = Path(root) if root else settings.workspace_root_path
    cmd_timeout = timeout if timeout is not None else settings.code_agent_command_timeout

    project_type = "generic"
    config_files: list[str] = []
    if commands is None:
        commands, project_type, config_files = discover_validation_commands(root_path)

    if not commands:
        return VerificationReport(
            passed=False,
            project_type=project_type,
            no_commands=True,
            config_files=config_files,
        )

    results: list[ValidationResult] = []
    errors: list[str] = []
    passed_all = True

    for command in commands:
        run = run_command(command, str(root_path), timeout=cmd_timeout)
        if not run.allowed:
            results.append(
                ValidationResult(
                    command=command,
                    passed=False,
                    exit_code=run.exit_code,
                    output_summary=run.blocked_reason or "blocked",
                    unavailable=True,
                    duration_ms=run.duration_ms,
                )
            )
            passed_all = False
            errors.append(run.blocked_reason or f"{command}: command blocked")
            continue

        summary = run.summary()
        results.append(
            ValidationResult(
                command=command,
                passed=run.passed,
                exit_code=run.exit_code,
                output_summary=summary,
                duration_ms=run.duration_ms,
            )
        )
        if not run.passed:
            passed_all = False
            errors.extend(parse_errors(summary))

    return VerificationReport(
        passed=passed_all,
        project_type=project_type,
        results=results,
        errors=errors,
        config_files=config_files,
    )
