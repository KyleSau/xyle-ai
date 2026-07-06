"""Build / test / repair loop for code-generation tasks.

Algorithm:
    1. apply code changes
    2. run the verification command(s)
    3. capture stdout/stderr
    4. if failed: summarize the error, ask the model to fix only the failing
       issue, apply the patch, and rerun
    5. stop after ``max_fix_attempts``
    6. report passed / failed / blocked honestly

The actual inspect -> patch -> validate machinery lives in
``BuildVerifiedCodeAgent`` (engine.py). This module exposes the loop under the
shape requested by the product spec (``CodeTaskResult``) and owns the canonical
error-focused repair prompt so there is a single source of truth for it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

DEFAULT_MAX_FIX_ATTEMPTS = 5


def build_repair_prompt(command: str, exit_code: int | None, output: str) -> str:
    """The error-focused prompt to send the model when verification fails."""
    return (
        "The previous code changes failed verification.\n\n"
        f"Command:\n{command}\n\n"
        f"Exit code:\n{exit_code}\n\n"
        f"Output:\n{output}\n\n"
        "Task:\n"
        "Fix the actual cause of the failure with the smallest safe code change.\n"
        "Do not rewrite unrelated code.\n"
        "Do not guess. Inspect relevant files first.\n"
        "After fixing, rerun the same verification command."
    )


@dataclass
class CodeTaskResult:
    """Honest result of a build/test/repair run.

    status:
        "passed"  – verification ran and succeeded
        "failed"  – verification ran and still failed after repairs
        "blocked" – verification could not run (no command, approval needed, ...)
    """

    status: str
    commands_run: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    fix_attempts: int = 0
    final_summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        # Keys match the product spec (camelCase).
        return {
            "status": self.status,
            "commandsRun": self.commands_run,
            "errors": self.errors,
            "fixAttempts": self.fix_attempts,
            "finalSummary": self.final_summary,
        }


class RepairLoop:
    """Run a build-verified code task and report it as a ``CodeTaskResult``."""

    def __init__(
        self,
        provider=None,
        *,
        workspace_root=None,
        trace_logger=None,
        max_fix_attempts: int = DEFAULT_MAX_FIX_ATTEMPTS,
    ) -> None:
        self.provider = provider
        self.workspace_root = workspace_root
        self.trace_logger = trace_logger
        self.max_fix_attempts = max_fix_attempts

    async def run(
        self,
        goal: str,
        *,
        conversation_id: str | None = None,
        model: str | None = None,
        auto_approve_patches: bool = False,
    ) -> CodeTaskResult:
        # Imported lazily to avoid a circular import (engine imports schema/etc.).
        from app.code_agent.engine import BuildVerifiedCodeAgent

        agent = BuildVerifiedCodeAgent(
            provider=self.provider,
            workspace_root=self.workspace_root,
            trace_logger=self.trace_logger,
            max_retries=self.max_fix_attempts,
        )
        result = await agent.run(
            goal,
            conversation_id=conversation_id,
            model=model,
            auto_approve_patches=auto_approve_patches,
        )
        return CodeTaskResult(
            status=result.status,
            commands_run=result.commands_run,
            errors=result.remaining_errors,
            fix_attempts=result.retry_count,
            final_summary=result.summary,
        )
