from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Awaitable

from app.prompts.registry import PromptRegistry


@dataclass
class EvalCase:
    name: str
    category: str
    task_type: str
    run: Callable[[], Awaitable[dict[str, Any]]]


class EvalRunner:
    """Run eval cases and log structured results."""

    def __init__(self, prompt_registry: PromptRegistry | None = None) -> None:
        self.prompts = prompt_registry or PromptRegistry()
        self.results: list[dict[str, Any]] = []

    async def run_case(self, case: EvalCase) -> dict[str, Any]:
        started = time.perf_counter()
        trace_id = str(uuid.uuid4())
        result: dict[str, Any]
        try:
            outcome = await case.run()
            passed = bool(outcome.get("passed"))
            result = {
                "eval_name": case.name,
                "category": case.category,
                "task_type": case.task_type,
                "model_provider": outcome.get("model_provider", "n/a"),
                "prompt_versions": self.prompts.active_versions(),
                "reasoning_effort": outcome.get("reasoning_effort", "n/a"),
                "passed": passed,
                "tokens": outcome.get("tokens", 0),
                "latency_ms": int((time.perf_counter() - started) * 1000),
                "tools_used": outcome.get("tools_used", []),
                "failure_reason": outcome.get("failure_reason"),
                "trace_id": outcome.get("trace_id", trace_id),
            }
        except Exception as exc:
            result = {
                "eval_name": case.name,
                "category": case.category,
                "task_type": case.task_type,
                "passed": False,
                "failure_reason": str(exc),
                "trace_id": trace_id,
                "latency_ms": int((time.perf_counter() - started) * 1000),
            }
        self.results.append(result)
        return result

    async def run_all(self, cases: list[EvalCase]) -> list[dict[str, Any]]:
        out = []
        for case in cases:
            out.append(await self.run_case(case))
        return out
