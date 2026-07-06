"""
Quality gate for Xyle answers.

Deterministic, code-based checks that score an answer 0-10 and decide whether it
needs a revision pass. This does NOT call the model — it is fast and free, and is
used both inline (after generation) and by the eval harness.

Important: do not just reward length. We penalize fluff, missing practical detail,
abrupt endings, and failure to address the request type.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Minimum useful character counts per depth (rough heuristic, not a hard truth).
_MIN_CHARS = {
    "concise": 200,
    "balanced": 500,
    "detailed": 1200,
    "deep_dive": 2000,
}

# Pipeline-mode pass thresholds (0-10).
_THRESHOLDS = {
    "fast": 5.0,
    "normal": 6.0,
    "detailed": 7.0,
    "deep_reasoning": 8.0,
    "research": 7.0,
    "coding": 7.0,
    "troubleshooting": 7.0,
    "recipe": 7.0,
    "tutor": 7.0,
}

_FILLER_PATTERNS = [
    re.compile(r"\bas an ai language model\b", re.I),
    re.compile(r"\bi cannot (browse|access) the internet\b", re.I),
    re.compile(r"\bi hope this helps\b", re.I),
    re.compile(r"\bin conclusion,? (this|the) (is|topic)\b", re.I),
    re.compile(r"\bthere are many (factors|things) to consider\b", re.I),
]

_HEADING = re.compile(r"(^|\n)\s{0,3}(#{1,6}\s|\*\*[^\n*]+\*\*\s*\n|[A-Z][^\n]{0,60}:\s*\n)", re.M)
_BULLET = re.compile(r"(^|\n)\s*([-*]|\d+\.)\s+\S", re.M)
_CODE_BLOCK = re.compile(r"```")
_NUMBER = re.compile(r"\d")
_ABRUPT_END = re.compile(r"[A-Za-z,;:\-]\s*$")


@dataclass
class QualityGateResult:
    score: float = 0.0
    passed: bool = True
    threshold: float = 6.0
    problems: list[str] = field(default_factory=list)
    required_improvements: list[str] = field(default_factory=list)
    checks: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "score": round(self.score, 2),
            "passed": self.passed,
            "threshold": self.threshold,
            "problems": self.problems,
            "required_improvements": self.required_improvements,
            "checks": self.checks,
        }


def _how_to_request(message: str) -> bool:
    return bool(re.search(r"\b(how (to|do|can)|step|guide|set up|setup|install|configure|build)\b", message, re.I))


def evaluate_quality(
    answer: str,
    *,
    response_depth: str = "detailed",
    response_mode: str = "general",
    pipeline_mode: str = "detailed",
    user_message: str = "",
    finish_reason: str | None = None,
    required_keywords: list[str] | None = None,
    web_used: bool = False,
    has_citations: bool = False,
) -> QualityGateResult:
    """Score an answer deterministically and decide if it needs improvement."""
    text = answer or ""
    length = len(text)
    min_chars = _MIN_CHARS.get(response_depth, 1200)

    problems: list[str] = []
    improvements: list[str] = []
    checks: dict = {}

    # Start from full marks and deduct.
    score = 10.0

    # 1. Length vs depth.
    length_ratio = length / min_chars if min_chars else 1.0
    checks["length"] = {"chars": length, "min_chars": min_chars, "ratio": round(length_ratio, 2)}
    if length < min_chars * 0.5:
        score -= 4.0
        problems.append(f"Far too short ({length} chars) for {response_depth} depth (expected ~{min_chars}+).")
        improvements.append("Add substantially more detail, steps, and examples.")
    elif length < min_chars:
        score -= 2.0
        problems.append(f"Shorter than expected ({length} chars) for {response_depth} depth.")
        improvements.append("Expand with more concrete detail.")

    # 2. Structure (headings/bullets) for detailed+ depths.
    has_heading = bool(_HEADING.search(text))
    has_bullets = bool(_BULLET.search(text))
    checks["structure"] = {"headings": has_heading, "bullets": has_bullets}
    if response_depth in {"detailed", "deep_dive"} and not (has_heading or has_bullets):
        score -= 1.5
        problems.append("No headings or bullet structure for a detailed answer.")
        improvements.append("Use headings and bullets to structure the answer.")

    # 3. Mode-specific expectations.
    if response_mode == "coding" and not _CODE_BLOCK.search(text):
        score -= 2.0
        problems.append("Coding answer has no code block.")
        improvements.append("Include working code in a fenced code block.")
    if response_mode == "recipe":
        if not _NUMBER.search(text):
            score -= 2.0
            problems.append("Recipe has no amounts/temperatures (no numbers found).")
            improvements.append("Add ingredient amounts, temperatures, and times.")
    if response_mode in {"troubleshooting"} and not has_bullets and not re.search(r"\b(step|cause|check|fix)\b", text, re.I):
        score -= 1.5
        problems.append("Troubleshooting answer lacks ranked causes/checks/fixes.")
        improvements.append("List likely causes in priority order with checks and fixes.")
    if response_mode == "tutor" and not re.search(r"\b(example|for instance|e\.g\.|such as)\b", text, re.I):
        score -= 1.0
        problems.append("Explanation lacks examples.")
        improvements.append("Add at least one concrete example.")

    # 4. How-to without steps.
    if _how_to_request(user_message) and not (has_bullets or re.search(r"\bstep\b", text, re.I)):
        score -= 1.5
        problems.append("How-to request answered without explicit steps.")
        improvements.append("Provide numbered step-by-step instructions.")

    # 5. Citations when web/RAG was used.
    if web_used and not has_citations and not re.search(r"https?://|\[\d+\]|\bsource\b", text, re.I):
        score -= 1.5
        problems.append("Web/RAG was used but the answer has no citations.")
        improvements.append("Cite the sources used.")

    # 6. finish_reason indicates truncation.
    if finish_reason == "length":
        score -= 1.0
        problems.append("Answer was cut off (finish_reason=length).")
        improvements.append("Complete the answer; it ended due to the token limit.")
    checks["finish_reason"] = finish_reason

    # 7. Abrupt ending (ends mid-sentence).
    stripped = text.rstrip()
    if stripped and _ABRUPT_END.search(stripped) and not stripped.endswith(("```", ":")):
        score -= 0.5
        problems.append("Answer appears to end abruptly mid-sentence.")

    # 8. Generic filler.
    filler_hits = [p.pattern for p in _FILLER_PATTERNS if p.search(text)]
    if filler_hits:
        score -= min(2.0, 0.5 * len(filler_hits))
        problems.append("Contains generic filler phrases.")
        improvements.append("Remove filler and replace with substantive content.")
    checks["filler_hits"] = len(filler_hits)

    # 9. Required keywords (used mostly by evals).
    missing_keywords: list[str] = []
    if required_keywords:
        lowered = text.lower()
        missing_keywords = [k for k in required_keywords if k.lower() not in lowered]
        if missing_keywords:
            score -= min(3.0, 0.6 * len(missing_keywords))
            problems.append(f"Missing required topics: {', '.join(missing_keywords)}.")
            improvements.append(f"Cover: {', '.join(missing_keywords)}.")
    checks["missing_keywords"] = missing_keywords

    # Empty / trivial answer.
    if length < 40:
        score = min(score, 1.0)
        problems.append("Answer is essentially empty.")

    score = max(0.0, min(10.0, score))
    threshold = _THRESHOLDS.get(pipeline_mode, 6.0)
    passed = score >= threshold

    return QualityGateResult(
        score=score,
        passed=passed,
        threshold=threshold,
        problems=problems,
        required_improvements=improvements,
        checks=checks,
    )


def threshold_for(pipeline_mode: str) -> float:
    return _THRESHOLDS.get(pipeline_mode, 6.0)
