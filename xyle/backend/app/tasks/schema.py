from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    BLOCKED = "blocked"
    FAILED = "failed"
    PASSED = "passed"


class VerificationMethod(str, Enum):
    TEST = "test"
    TYPECHECK = "typecheck"
    CITATION_CHECK = "citation_check"
    SCHEMA_CHECK = "schema_check"
    HUMAN_REVIEW = "human_review"
    MODEL_VERIFIER = "model_verifier"
    NONE = "none"


@dataclass
class Task:
    id: str
    title: str
    description: str
    parent_goal: str
    dependencies: list[str] = field(default_factory=list)
    required_context: list[str] = field(default_factory=list)
    input_artifacts: list[str] = field(default_factory=list)
    expected_output_artifacts: list[str] = field(default_factory=list)
    allowed_tools: list[str] = field(default_factory=list)
    success_criteria: list[str] = field(default_factory=list)
    verification_method: str = VerificationMethod.MODEL_VERIFIER.value
    status: str = TaskStatus.PENDING.value
    result_summary: str | None = None
    failure_reason: str | None = None
    retries: int = 0
    tool_calls: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "parent_goal": self.parent_goal,
            "dependencies": self.dependencies,
            "required_context": self.required_context,
            "input_artifacts": self.input_artifacts,
            "expected_output_artifacts": self.expected_output_artifacts,
            "allowed_tools": self.allowed_tools,
            "success_criteria": self.success_criteria,
            "verification_method": self.verification_method,
            "status": self.status,
            "result_summary": self.result_summary,
            "failure_reason": self.failure_reason,
            "retries": self.retries,
            "tool_calls": self.tool_calls,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Task:
        return cls(
            id=data["id"],
            title=data["title"],
            description=data.get("description", ""),
            parent_goal=data.get("parent_goal", ""),
            dependencies=data.get("dependencies", []),
            required_context=data.get("required_context", []),
            input_artifacts=data.get("input_artifacts", []),
            expected_output_artifacts=data.get("expected_output_artifacts", []),
            allowed_tools=data.get("allowed_tools", []),
            success_criteria=data.get("success_criteria", []),
            verification_method=data.get("verification_method", VerificationMethod.MODEL_VERIFIER.value),
            status=data.get("status", TaskStatus.PENDING.value),
            result_summary=data.get("result_summary"),
            failure_reason=data.get("failure_reason"),
            retries=data.get("retries", 0),
            tool_calls=data.get("tool_calls", []),
        )


@dataclass
class TaskGraph:
    id: str
    parent_goal: str
    restated_goal: str
    tasks: list[Task] = field(default_factory=list)
    status: str = "pending"
    active_task_id: str | None = None
    conversation_id: str | None = None
    trace_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "parent_goal": self.parent_goal,
            "restated_goal": self.restated_goal,
            "tasks": [t.to_dict() for t in self.tasks],
            "status": self.status,
            "active_task_id": self.active_task_id,
            "conversation_id": self.conversation_id,
            "trace_id": self.trace_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TaskGraph:
        return cls(
            id=data["id"],
            parent_goal=data["parent_goal"],
            restated_goal=data.get("restated_goal", data["parent_goal"]),
            tasks=[Task.from_dict(t) for t in data.get("tasks", [])],
            status=data.get("status", "pending"),
            active_task_id=data.get("active_task_id"),
            conversation_id=data.get("conversation_id"),
            trace_id=data.get("trace_id"),
        )

    def get_task(self, task_id: str) -> Task | None:
        for task in self.tasks:
            if task.id == task_id:
                return task
        return None

    def ready_tasks(self) -> list[Task]:
        passed = {t.id for t in self.tasks if t.status == TaskStatus.PASSED.value}
        ready = []
        for task in self.tasks:
            if task.status != TaskStatus.PENDING.value:
                continue
            if all(dep in passed for dep in task.dependencies):
                ready.append(task)
        return ready


@dataclass
class TaskCheckpoint:
    task_id: str
    task_title: str
    files_changed: list[str] = field(default_factory=list)
    tools_used: list[str] = field(default_factory=list)
    important_decisions: list[str] = field(default_factory=list)
    result_summary: str = ""
    verification_result: str = ""
    next_recommended_task: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "task_title": self.task_title,
            "files_changed": self.files_changed,
            "tools_used": self.tools_used,
            "important_decisions": self.important_decisions,
            "result_summary": self.result_summary,
            "verification_result": self.verification_result,
            "next_recommended_task": self.next_recommended_task,
        }


@dataclass
class TaskVerificationResult:
    task_id: str
    passed: bool
    confidence: float = 0.0
    issues: list[str] = field(default_factory=list)
    required_fixes: list[str] = field(default_factory=list)
    verification_evidence: list[str] = field(default_factory=list)
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "passed": self.passed,
            "confidence": self.confidence,
            "issues": self.issues,
            "required_fixes": self.required_fixes,
            "verification_evidence": self.verification_evidence,
            "summary": self.summary,
        }
