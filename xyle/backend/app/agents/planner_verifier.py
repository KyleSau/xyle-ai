from __future__ import annotations

from typing import Any

from app.providers.base import ModelProvider


class PlannerAgent:
    """Decomposes tasks into substeps for deep/max reasoning."""

    async def plan(
        self,
        provider: ModelProvider,
        task: str,
        *,
        model: str | None = None,
        context_hint: str = "",
    ) -> dict[str, Any]:
        prompt = (
            "Create a concise numbered plan (3-6 steps) for the task below. "
            "Return ONLY the plan, no chain-of-thought essay.\n\n"
            f"Context: {context_hint or 'none'}\n"
            f"Task: {task}"
        )
        messages = [
            {"role": "system", "content": "You are a planning module. Output concise actionable steps only."},
            {"role": "user", "content": prompt},
        ]
        raw = await provider.chat(messages, model=model, max_tokens=400, stream=False)
        text = raw if isinstance(raw, str) else ""
        steps = [line.strip() for line in text.splitlines() if line.strip()]
        return {
            "summary": "I decomposed the task into substeps.",
            "steps": steps[:8],
            "raw_plan": text[:2000],
        }


class VerifierAgent:
    """Checks answer quality against evidence before final delivery."""

    async def verify(
        self,
        provider: ModelProvider,
        answer: str,
        evidence: dict[str, Any],
        *,
        model: str | None = None,
        task: str = "",
    ) -> dict[str, Any]:
        evidence_text = str(evidence)[:3000]
        prompt = (
            "Review the draft answer against the evidence. "
            "Reply in this exact format:\n"
            "PASS or FAIL\n"
            "SUMMARY: one concise sentence\n"
            "ISSUES: comma-separated list or none\n\n"
            f"Task: {task}\n"
            f"Evidence: {evidence_text}\n"
            f"Draft answer: {answer[:3000]}"
        )
        messages = [
            {"role": "system", "content": "You are a verification module. Be strict but practical."},
            {"role": "user", "content": prompt},
        ]
        raw = await provider.chat(messages, model=model, max_tokens=300, stream=False)
        text = raw if isinstance(raw, str) else ""
        passed = text.strip().upper().startswith("PASS")
        summary = "I verified the answer against available evidence."
        if "SUMMARY:" in text:
            summary = text.split("SUMMARY:", 1)[1].split("\n")[0].strip() or summary
        issues = []
        if "ISSUES:" in text:
            issue_line = text.split("ISSUES:", 1)[1].split("\n")[0].strip()
            if issue_line.lower() not in {"none", "n/a", ""}:
                issues = [i.strip() for i in issue_line.split(",") if i.strip()]
        return {"passed": passed, "summary": summary, "issues": issues, "raw": text[:1500]}
