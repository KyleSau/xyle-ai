from __future__ import annotations

import re

ResponseDepth = str  # concise | balanced | detailed | deep_dive
ResponseMode = str  # general | recipe | coding | troubleshooting | tutor | research | brainstorming

DEPTH_INSTRUCTIONS: dict[str, str] = {
    "concise": "Answer briefly and directly. Include only the essential information.",
    "balanced": "Give a clear, useful answer with enough detail to be helpful.",
    "detailed": "Give a thorough answer with step-by-step detail, examples, practical tips, and common mistakes.",
    "deep_dive": (
        "Give a comprehensive answer. Explain reasoning, tradeoffs, examples, edge cases, "
        "implementation details, and troubleshooting."
    ),
}

MODE_INSTRUCTIONS: dict[str, str] = {
    "general": "",
    "recipe": (
        "When answering cooking questions:\n"
        "- Give exact ingredient amounts\n"
        "- Include equipment\n"
        "- Include prep order\n"
        "- Include heat levels\n"
        "- Include cooking times\n"
        "- Include visual/tactile cues\n"
        "- Explain why important steps matter\n"
        "- Include common mistakes\n"
        "- Include substitutions\n"
        "- Include storage and reheating notes\n"
        "- Make the food taste good, not just technically work"
    ),
    "troubleshooting": (
        "Diagnose likely causes in priority order. For each cause, include how to check it, "
        "what result to expect, and how to fix it."
    ),
    "coding": (
        "Explain the architecture first. Then provide implementation steps, file paths, code, edge cases, and testing notes."
    ),
    "tutor": "Teach step by step. Use simple explanations, examples, and checks for understanding.",
    "research": (
        "Give a structured answer. Separate facts, uncertainty, sources, and recommendations when web/RAG is available."
    ),
    "brainstorming": "Generate multiple options. Group them by theme. Include strong recommendations and tradeoffs.",
}

RECIPE_KEYWORDS = re.compile(
    r"\b(recipe|cook|cooking|meal prep|grill|grilling|marinade|bake|baking|roast|"
    r"food|chicken|beef|salmon|rice|bowl|bowls|macros|protein|dinner|lunch|breakfast|"
    r"ingredients|kitchen|saut[eé]|simmer|boil|fry|steak|pasta|soup|salad)\b",
    re.I,
)
TROUBLESHOOT_KEYWORDS = re.compile(r"\b(debug|fix|error|not working|broken|fails|issue|troubleshoot|why does)\b", re.I)
CODING_KEYWORDS = re.compile(
    r"\b(code|build|implement|cursor|next\.js|fastapi|react|typescript|python|function|class|api|refactor)\b",
    re.I,
)
TUTOR_KEYWORDS = re.compile(r"\b(explain|teach|what is|what are|how does|how do|walk me through|help me understand)\b", re.I)
BROAD_PROMPT_KEYWORDS = re.compile(
    r"\b(give me a recipe|detailed recipe|explain this|how do i build|help me plan|"
    r"what should i do|debug this|compare these|teach me|meal plan|architecture|design a)\b",
    re.I,
)
SIMPLE_FACT_KEYWORDS = re.compile(
    r"^(what is \d+\s*[\+\-\*\/]\s*\d+|define \w+ briefly|what time is it)\??$",
    re.I,
)

MODIFIER_INSTRUCTIONS: dict[str, str] = {
    "continue": "Continue exactly where you left off. Do not restart.",
    "more_detail": (
        "Expand your previous answer with significantly more detail, intermediate steps, examples, "
        "common mistakes, and practical tips."
    ),
    "step_by_step": "Rewrite your previous answer as a step-by-step guide.",
    "examples": "Add concrete examples to your previous answer.",
    "practical": "Make your previous answer more practical and actionable.",
    "expand": (
        "Expand your previous answer with significantly more detail, intermediate steps, examples, "
        "common mistakes, and practical tips."
    ),
    "critique": (
        "Critique your previous answer honestly: list what was missing, vague, or weak, then "
        "provide an improved version that fixes those issues."
    ),
    "regenerate_deeper": (
        "Regenerate your previous answer with much greater depth: assumptions, tradeoffs, edge cases, "
        "concrete examples, troubleshooting, and implementation details. Do not pad with filler."
    ),
}


def detect_response_mode(message: str, explicit_mode: str | None = None) -> tuple[str, str | None]:
    """Return (effective_mode, auto_detected_mode or None)."""
    if explicit_mode and explicit_mode != "general":
        return explicit_mode, None
    if RECIPE_KEYWORDS.search(message):
        return "recipe", "recipe"
    if TROUBLESHOOT_KEYWORDS.search(message):
        return "troubleshooting", "troubleshooting"
    if CODING_KEYWORDS.search(message):
        return "coding", "coding"
    if TUTOR_KEYWORDS.search(message):
        return "tutor", "tutor"
    return explicit_mode or "general", None


def is_broad_prompt(message: str) -> bool:
    if SIMPLE_FACT_KEYWORDS.match(message.strip()):
        return False
    return bool(BROAD_PROMPT_KEYWORDS.search(message))


def detect_response_depth(message: str, explicit_depth: str | None = None) -> str:
    """Auto-pick a response depth from the message.

    If an explicit, non-auto depth is provided, it is respected (keeps eval/API
    callers deterministic). Otherwise the depth is inferred from the prompt.
    """
    if explicit_depth and explicit_depth not in {"auto", ""}:
        return explicit_depth

    msg = message.strip()
    if not msg:
        return "detailed"

    # Trivial factual lookups → short and direct.
    if SIMPLE_FACT_KEYWORDS.match(msg):
        return "concise"

    # Big, open-ended asks → go deep.
    if is_broad_prompt(msg):
        return "deep_dive"

    # Technical work benefits from thorough, structured answers.
    if CODING_KEYWORDS.search(msg) or TROUBLESHOOT_KEYWORDS.search(msg):
        return "detailed"

    # Short, casual questions → balanced (don't over-explain).
    word_count = len(msg.split())
    if word_count <= 6:
        return "balanced"

    return "detailed"


def should_retry_short_answer(
    answer: str,
    *,
    response_depth: str,
    user_message: str,
) -> bool:
    if response_depth not in {"detailed", "deep_dive"}:
        return False
    if len(answer) >= 500:
        return False
    return is_broad_prompt(user_message)


def build_mode_system_extensions(
    *,
    response_depth: str,
    response_mode: str,
    modifier: str | None = None,
) -> list[str]:
    parts: list[str] = []
    depth_inst = DEPTH_INSTRUCTIONS.get(response_depth, DEPTH_INSTRUCTIONS["detailed"])
    if depth_inst:
        parts.append(f"Response depth ({response_depth}): {depth_inst}")
    mode_inst = MODE_INSTRUCTIONS.get(response_mode, "")
    if mode_inst:
        parts.append(f"Task mode ({response_mode}):\n{mode_inst}")
    if modifier and modifier in MODIFIER_INSTRUCTIONS:
        parts.append(f"Follow-up instruction: {MODIFIER_INSTRUCTIONS[modifier]}")
    return parts
