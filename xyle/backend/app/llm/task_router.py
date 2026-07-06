"""
Lightweight task router for Xyle.

Classifies a user message into a task type using fast keyword rules, then maps
that to a response mode, suggested depth, pipeline mode, token budget, and tool
hints. Keyword rules run first (cheap, deterministic); an optional model-based
classifier can refine ambiguous cases but is not required.

The detected task affects:
- system prompt additions (via response_mode -> generation/modes.py)
- response pipeline mode
- max output tokens
- tool usage hints
- quality-gate expectations
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


# Canonical task types
TASK_TYPES = [
    "general",
    "coding",
    "debugging",
    "recipe",
    "planning",
    "research",
    "news",
    "video_analysis",
    "explanation",
    "comparison",
    "troubleshooting",
    "creative",
    "personal_advice",
]


@dataclass
class TaskClassification:
    task_type: str = "general"
    response_mode: str = "general"
    suggested_depth: str = "detailed"
    pipeline_mode: str = "detailed"
    max_output_tokens: int = 3072
    needs_tools: bool = False
    needs_web: bool = False
    confidence: float = 0.5
    matched: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "task_type": self.task_type,
            "response_mode": self.response_mode,
            "suggested_depth": self.suggested_depth,
            "pipeline_mode": self.pipeline_mode,
            "max_output_tokens": self.max_output_tokens,
            "needs_tools": self.needs_tools,
            "needs_web": self.needs_web,
            "confidence": self.confidence,
            "matched": self.matched,
        }


# Ordered rules: (task_type, compiled_regex). First strong match wins, but we
# also collect all matches to compute confidence.
_RULES: list[tuple[str, re.Pattern]] = [
    ("recipe", re.compile(
        r"\b(recipe|cook|cooking|grill|grilling|marinade|bake|baking|roast|saut[eé]|"
        r"simmer|fry|ingredients|meal prep|chicken|beef|steak|salmon|pasta|soup|bowl)\b", re.I)),
    ("debugging", re.compile(
        r"\b(debug|error|stack ?trace|traceback|exception|not working|doesn'?t work|"
        r"broken|fails?|failing|bug|crash|why does .* (not|fail))\b", re.I)),
    ("troubleshooting", re.compile(
        r"\b(troubleshoot|diagnose|fix|won'?t start|can'?t connect|keeps? (crashing|failing)|"
        r"slow|hangs?|timeout)\b", re.I)),
    ("coding", re.compile(
        r"\b(code|implement|build|refactor|function|class|api|endpoint|component|"
        r"cursor|next\.?js|fastapi|react|typescript|python|sql|regex|patch|snippet)\b", re.I)),
    ("news", re.compile(r"\b(news|headlines?|breaking|today'?s|this week'?s)\b", re.I)),
    ("video_analysis", re.compile(r"\b(youtube|video|transcript|crap meter|this clip|watch this)\b", re.I)),
    ("research", re.compile(
        r"\b(latest|current|recent|today|right now|as of|2025|2026|who won|stock price|"
        r"research|cite|sources?|study|studies)\b", re.I)),
    ("comparison", re.compile(r"\b(compare|comparison|vs\.?|versus|difference between|better than|pros and cons)\b", re.I)),
    ("planning", re.compile(
        r"\b(plan|design|architecture|roadmap|strategy|mvp|how (should|would) i build|"
        r"break (this )?down|organize|outline a)\b", re.I)),
    ("explanation", re.compile(
        r"\b(explain|what is|what are|what'?s|how does|how do|why is|why does|teach me|"
        r"help me understand|walk me through|eli5)\b", re.I)),
    ("personal_advice", re.compile(r"\b(should i|advice|recommend|what would you do|help me decide)\b", re.I)),
    ("creative", re.compile(r"\b(write a (poem|story|song|script)|brainstorm|come up with|imagine|fiction)\b", re.I)),
]

# task_type -> response_mode (modes defined in app/generation/modes.py)
_MODE_FOR_TASK = {
    "general": "general",
    "coding": "coding",
    "debugging": "troubleshooting",
    "troubleshooting": "troubleshooting",
    "recipe": "recipe",
    "planning": "general",
    "research": "research",
    "news": "research",
    "video_analysis": "research",
    "explanation": "tutor",
    "comparison": "general",
    "creative": "brainstorming",
    "personal_advice": "general",
}

# task_type -> pipeline mode (defined in app/llm/response_pipeline.py)
_PIPELINE_FOR_TASK = {
    "general": "normal",
    "coding": "coding",
    "debugging": "troubleshooting",
    "troubleshooting": "troubleshooting",
    "recipe": "recipe",
    "planning": "deep_reasoning",
    "research": "research",
    "news": "research",
    "video_analysis": "research",
    "explanation": "tutor",
    "comparison": "detailed",
    "creative": "normal",
    "personal_advice": "detailed",
}

_DEPTH_FOR_TASK = {
    "general": "detailed",
    "coding": "detailed",
    "debugging": "detailed",
    "troubleshooting": "detailed",
    "recipe": "detailed",
    "planning": "deep_dive",
    "research": "detailed",
    "news": "detailed",
    "video_analysis": "detailed",
    "explanation": "detailed",
    "comparison": "detailed",
    "creative": "balanced",
    "personal_advice": "detailed",
}

_TOOL_TASKS = {"research", "news", "video_analysis", "debugging", "coding"}
_WEB_TASKS = {"research", "news"}

_SIMPLE_FACT = re.compile(r"^(what is \d+\s*[\+\-\*\/]\s*\d+|hi|hello|hey|thanks?|thank you)\b", re.I)


def _depth_to_tokens(depth: str) -> int:
    return {"concise": 1024, "balanced": 2048, "detailed": 3072, "deep_dive": 4096}.get(depth, 3072)


def classify_task(message: str, *, explicit_mode: str | None = None) -> TaskClassification:
    """Classify a user message using keyword rules. Cheap and deterministic."""
    text = (message or "").strip()

    # Trivial greetings / arithmetic -> general + concise, no scaffolding.
    if _SIMPLE_FACT.match(text) or len(text) < 8:
        return TaskClassification(
            task_type="general",
            response_mode=explicit_mode or "general",
            suggested_depth="concise",
            pipeline_mode="fast",
            max_output_tokens=_depth_to_tokens("concise"),
            confidence=0.4,
        )

    matched: list[str] = []
    scores: dict[str, int] = {}
    for task_type, pattern in _RULES:
        found = pattern.findall(text)
        if found:
            scores[task_type] = scores.get(task_type, 0) + len(found)
            matched.append(task_type)

    if not scores:
        task_type = "general"
        confidence = 0.45
    else:
        task_type = max(scores, key=lambda k: scores[k])
        total = sum(scores.values())
        confidence = min(0.95, 0.5 + scores[task_type] / max(total, 1) * 0.45)

    # Explicit user-selected mode (not general) overrides auto mode mapping but
    # keeps the detected task type for tool/pipeline hints.
    response_mode = explicit_mode if (explicit_mode and explicit_mode != "general") else _MODE_FOR_TASK.get(task_type, "general")
    depth = _DEPTH_FOR_TASK.get(task_type, "detailed")
    pipeline_mode = _PIPELINE_FOR_TASK.get(task_type, "normal")

    return TaskClassification(
        task_type=task_type,
        response_mode=response_mode,
        suggested_depth=depth,
        pipeline_mode=pipeline_mode,
        max_output_tokens=_depth_to_tokens(depth),
        needs_tools=task_type in _TOOL_TASKS,
        needs_web=task_type in _WEB_TASKS,
        confidence=round(confidence, 2),
        matched=sorted(set(matched)),
    )
