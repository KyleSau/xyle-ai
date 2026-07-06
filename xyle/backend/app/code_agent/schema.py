from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class CodeAgentState(str, Enum):
    PLANNING = "planning"
    INSPECTING = "inspecting"
    EDITING = "editing"
    VALIDATING = "validating"
    FIXING = "fixing"
    PASSED = "passed"
    FAILED = "failed"
    BLOCKED = "blocked"


@dataclass
class ValidationResult:
    command: str
    passed: bool
    exit_code: int | None = None
    output_summary: str = ""
    skipped: bool = False
    unavailable: bool = False
    duration_ms: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "command": self.command,
            "passed": self.passed,
            "exit_code": self.exit_code,
            "output_summary": self.output_summary,
            "skipped": self.skipped,
            "unavailable": self.unavailable,
            "duration_ms": self.duration_ms,
        }


@dataclass
class CodeAgentResult:
    status: str
    state: str = CodeAgentState.PLANNING.value
    files_inspected: list[str] = field(default_factory=list)
    files_changed: list[str] = field(default_factory=list)
    commands_run: list[str] = field(default_factory=list)
    validation_results: list[dict[str, Any]] = field(default_factory=list)
    remaining_errors: list[str] = field(default_factory=list)
    retry_count: int = 0
    summary: str = ""
    next_steps: list[str] = field(default_factory=list)
    plan: str = ""
    timeline: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "state": self.state,
            "files_inspected": self.files_inspected,
            "files_changed": self.files_changed,
            "commands_run": self.commands_run,
            "validation_results": self.validation_results,
            "remaining_errors": self.remaining_errors,
            "retry_count": self.retry_count,
            "summary": self.summary,
            "next_steps": self.next_steps,
            "plan": self.plan,
            "timeline": self.timeline,
        }
