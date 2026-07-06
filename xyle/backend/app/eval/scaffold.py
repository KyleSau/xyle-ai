"""Scaffold for future eval runner — not implemented in MVP."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class EvalTask:
    name: str
    reward_type: str  # tests_pass | exact_answer | schema_valid | rag_cited | sql_result | browser_state
    input_data: dict
    expected: dict


class EvalRunner:
    status = "scaffold"

    async def run(self, tasks: list[EvalTask]) -> list[dict]:
        raise NotImplementedError("EvalRunner scaffold only")


class FineTuneTraceExporter:
    status = "scaffold"

    def export_jsonl(self, path: str) -> None:
        raise NotImplementedError("FineTuneTraceExporter scaffold only")


class RLVRTaskFormat:
    status = "scaffold"

    @staticmethod
    def validate(task: dict) -> bool:
        raise NotImplementedError("RLVRTaskFormat scaffold only")
