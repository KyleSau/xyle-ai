from __future__ import annotations

import json
import re
from typing import Any

from app.providers.base import ModelProvider
from app.tasks.schema import Task, TaskVerificationResult, VerificationMethod
from app.tools.sandbox import run_python_sandbox


class TaskVerifierAgent:
    """Verifies individual task outputs against success criteria."""

    async def verify_task(
        self,
        provider: ModelProvider,
        task: Task,
        output: str,
        evidence: dict[str, Any],
        *,
        model: str | None = None,
    ) -> TaskVerificationResult:
        method = task.verification_method

        if method == VerificationMethod.NONE.value:
            return TaskVerificationResult(
                task_id=task.id,
                passed=True,
                confidence=1.0,
                summary="No verification required.",
            )

        if method == VerificationMethod.CITATION_CHECK.value:
            return self._citation_check(task, output, evidence)

        if method == VerificationMethod.SCHEMA_CHECK.value:
            return self._schema_check(task, output)

        if method == VerificationMethod.TEST.value:
            return self._test_check(task, output)

        return await self._model_verify(provider, task, output, evidence, model=model)

    def _citation_check(self, task: Task, output: str, evidence: dict[str, Any]) -> TaskVerificationResult:
        chunks = evidence.get("retrieved_chunks", [])
        if not chunks:
            return TaskVerificationResult(
                task_id=task.id,
                passed=False,
                confidence=0.3,
                issues=["No retrieved chunks to cite"],
                summary="Citation check failed — no sources.",
            )
        cited = any(c.get("filename", "") in output for c in chunks)
        grounded = any(c.get("text", "")[:40].lower() in output.lower() for c in chunks)
        passed = cited or grounded
        return TaskVerificationResult(
            task_id=task.id,
            passed=passed,
            confidence=0.8 if passed else 0.2,
            issues=[] if passed else ["Answer not grounded in retrieved chunks"],
            verification_evidence=[c.get("filename", "") for c in chunks[:3]],
            summary="Citations match retrieved sources." if passed else "Missing citation grounding.",
        )

    def _schema_check(self, task: Task, output: str) -> TaskVerificationResult:
        match = re.search(r"\{.*\}|\[.*\]", output, re.DOTALL)
        if not match:
            return TaskVerificationResult(
                task_id=task.id,
                passed=False,
                issues=["No JSON found in output"],
                summary="Schema check failed.",
            )
        try:
            json.loads(match.group())
            return TaskVerificationResult(task_id=task.id, passed=True, confidence=0.9, summary="Valid JSON output.")
        except json.JSONDecodeError as exc:
            return TaskVerificationResult(
                task_id=task.id,
                passed=False,
                issues=[str(exc)],
                summary="Invalid JSON.",
            )

    def _test_check(self, task: Task, output: str) -> TaskVerificationResult:
        code_blocks = re.findall(r"```(?:python)?\n(.*?)```", output, re.DOTALL)
        if not code_blocks:
            code_blocks = [output] if "def " in output or "print(" in output else []
        if not code_blocks:
            return TaskVerificationResult(
                task_id=task.id,
                passed=False,
                issues=["No executable code found"],
                summary="Test check could not run.",
            )
        result = run_python_sandbox(code_blocks[0])
        passed = result.get("exit_code") == 0
        evidence = [result.get("stdout", "")[:200], result.get("stderr", "")[:200]]
        return TaskVerificationResult(
            task_id=task.id,
            passed=passed,
            confidence=0.85 if passed else 0.3,
            issues=[] if passed else [result.get("stderr") or result.get("error") or "Execution failed"],
            verification_evidence=[e for e in evidence if e],
            summary="Code executed successfully." if passed else "Code execution failed.",
        )

    async def _model_verify(
        self,
        provider: ModelProvider,
        task: Task,
        output: str,
        evidence: dict[str, Any],
        model: str | None = None,
    ) -> TaskVerificationResult:
        criteria = "; ".join(task.success_criteria) or "Task is complete"
        prompt = (
            "Verify whether the task output satisfies the success criteria.\n"
            "Reply exactly:\n"
            "PASS or FAIL\n"
            "CONFIDENCE: 0.0-1.0\n"
            "SUMMARY: one sentence\n"
            "ISSUES: comma-separated or none\n"
            "FIXES: comma-separated or none\n\n"
            f"Task: {task.title}\n"
            f"Description: {task.description}\n"
            f"Success criteria: {criteria}\n"
            f"Evidence: {str(evidence)[:2000]}\n"
            f"Output: {output[:2500]}"
        )
        messages = [
            {"role": "system", "content": "You verify task outputs. Check for hallucinated files or fake test results."},
            {"role": "user", "content": prompt},
        ]
        raw = await provider.chat(messages, model=model, max_tokens=300, stream=False)
        text = raw if isinstance(raw, str) else ""
        passed = text.strip().upper().startswith("PASS")
        confidence = 0.7
        if "CONFIDENCE:" in text:
            try:
                confidence = float(re.search(r"CONFIDENCE:\s*([0-9.]+)", text).group(1))
            except (AttributeError, ValueError):
                pass
        summary = "Task verified."
        if "SUMMARY:" in text:
            summary = text.split("SUMMARY:", 1)[1].split("\n")[0].strip()
        issues = self._parse_list_field(text, "ISSUES")
        fixes = self._parse_list_field(text, "FIXES")
        return TaskVerificationResult(
            task_id=task.id,
            passed=passed,
            confidence=confidence,
            issues=issues,
            required_fixes=fixes,
            summary=summary,
        )

    def _parse_list_field(self, text: str, field: str) -> list[str]:
        if f"{field}:" not in text:
            return []
        line = text.split(f"{field}:", 1)[1].split("\n")[0].strip()
        if line.lower() in {"none", "n/a", ""}:
            return []
        return [x.strip() for x in line.split(",") if x.strip()]
