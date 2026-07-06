from __future__ import annotations

import json
import re
import uuid
from typing import Any

from app.config import settings
from app.reasoning_effort import ReasoningEffort
from app.providers.base import ModelProvider
from app.tasks.schema import Task, TaskGraph, TaskStatus, VerificationMethod


COMPLEX_KEYWORDS = (
    "build", "implement", "create", "design", "refactor", "research",
    "analyze", "compare", "migrate", "integrate", "pipeline", "architecture",
)


def should_use_task_graph(effort: ReasoningEffort, message: str) -> bool:
    lowered = message.lower()
    is_complex = len(message) > 180 or sum(1 for k in COMPLEX_KEYWORDS if k in lowered) >= 2

    if effort == ReasoningEffort.FAST:
        return False
    if effort == ReasoningEffort.NORMAL:
        return is_complex
    if effort == ReasoningEffort.DEEP:
        return is_complex or len(message) > 120
    if effort == ReasoningEffort.MAX:
        return is_complex or len(message) > 80
    return False


def _fallback_tasks(goal: str) -> list[Task]:
    """Practical 3-step decomposition when model JSON fails."""
    base = goal.strip()
    return [
        Task(
            id="T1",
            title="Clarify goal and constraints",
            description=f"Restate the goal and list constraints for: {base[:200]}",
            parent_goal=base,
            success_criteria=["Goal is restated clearly", "Constraints are listed"],
            verification_method=VerificationMethod.MODEL_VERIFIER.value,
            allowed_tools=["vector_search"],
        ),
        Task(
            id="T2",
            title="Execute core work",
            description="Perform the main work required by the goal using minimal context.",
            parent_goal=base,
            dependencies=["T1"],
            success_criteria=["Core deliverable is produced"],
            verification_method=VerificationMethod.MODEL_VERIFIER.value,
            allowed_tools=["vector_search", "run_python", "read_file"],
        ),
        Task(
            id="T3",
            title="Verify and summarize",
            description="Verify outputs against success criteria and summarize for the user.",
            parent_goal=base,
            dependencies=["T2"],
            success_criteria=["Verification completed", "Final summary is accurate"],
            verification_method=VerificationMethod.MODEL_VERIFIER.value,
        ),
    ]


class TaskDecomposer:
    def __init__(self, provider: ModelProvider) -> None:
        self.provider = provider

    async def decompose(
        self,
        goal: str,
        *,
        model: str | None = None,
        max_tasks: int | None = None,
    ) -> TaskGraph:
        limit = max_tasks or settings.task_max_per_graph
        restated = await self._restate_goal(goal, model=model)

        prompt = (
            f"Break this goal into 3-{limit} small bounded tasks as a JSON array.\n"
            "Each task object must include: id, title, description, dependencies (task ids), "
            "success_criteria (array), verification_method (one of: model_verifier, citation_check, test, schema_check, none), "
            "allowed_tools (subset of: vector_search, read_file, run_python, list_files).\n"
            "Keep tasks practical. Return ONLY valid JSON array.\n\n"
            f"Goal: {restated}"
        )
        messages = [
            {"role": "system", "content": "You decompose goals into verifiable tasks. Output JSON only."},
            {"role": "user", "content": prompt},
        ]
        raw = await self.provider.chat(messages, model=model, max_tokens=1200, stream=False)
        text = raw if isinstance(raw, str) else ""

        tasks = self._parse_tasks(text, restated, limit)
        if not tasks:
            tasks = _fallback_tasks(restated)

        graph_id = str(uuid.uuid4())
        return TaskGraph(
            id=graph_id,
            parent_goal=goal,
            restated_goal=restated,
            tasks=tasks[:limit],
            status="running",
        )

    async def _restate_goal(self, goal: str, model: str | None = None) -> str:
        messages = [
            {"role": "system", "content": "Restate the user goal in one clear sentence. No preamble."},
            {"role": "user", "content": goal},
        ]
        raw = await self.provider.chat(messages, model=model, max_tokens=120, stream=False)
        return (raw if isinstance(raw, str) else goal).strip() or goal

    def _parse_tasks(self, text: str, parent_goal: str, limit: int) -> list[Task]:
        match = re.search(r"\[\s*\{.*\}\s*\]", text, re.DOTALL)
        if not match:
            return []
        try:
            data = json.loads(match.group())
        except json.JSONDecodeError:
            return []
        tasks: list[Task] = []
        for i, item in enumerate(data[:limit]):
            task_id = item.get("id") or f"T{i + 1}"
            tasks.append(
                Task(
                    id=task_id,
                    title=item.get("title", f"Task {task_id}"),
                    description=item.get("description", ""),
                    parent_goal=parent_goal,
                    dependencies=item.get("dependencies", []),
                    required_context=item.get("required_context", []),
                    allowed_tools=item.get("allowed_tools", []),
                    success_criteria=item.get("success_criteria", ["Task output is complete"]),
                    verification_method=item.get("verification_method", VerificationMethod.MODEL_VERIFIER.value),
                )
            )
        return tasks
