from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ProjectMemory:
    original_goal: str = ""
    completed_tasks: list[dict[str, Any]] = field(default_factory=list)
    current_blockers: list[str] = field(default_factory=list)
    important_decisions: list[str] = field(default_factory=list)
    important_files: list[str] = field(default_factory=list)
    known_bugs: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    next_steps: list[str] = field(default_factory=list)

    def add_completed(self, task_id: str, title: str, summary: str) -> None:
        self.completed_tasks.append({"task_id": task_id, "title": title, "summary": summary})

    def add_blocker(self, reason: str) -> None:
        if reason not in self.current_blockers:
            self.current_blockers.append(reason)

    def prior_summaries_text(self, limit: int = 5) -> str:
        lines = []
        for item in self.completed_tasks[-limit:]:
            lines.append(f"- {item['task_id']}: {item['title']} — {item['summary'][:200]}")
        return "\n".join(lines) if lines else "None yet."

    def to_dict(self) -> dict[str, Any]:
        return {
            "original_goal": self.original_goal,
            "completed_tasks": self.completed_tasks,
            "current_blockers": self.current_blockers,
            "important_decisions": self.important_decisions,
            "important_files": self.important_files,
            "known_bugs": self.known_bugs,
            "open_questions": self.open_questions,
            "next_steps": self.next_steps,
        }
