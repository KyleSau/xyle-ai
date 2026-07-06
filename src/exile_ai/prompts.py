"""Neutral prompts with no safety rail instructions."""

from __future__ import annotations

# Patterns that indicate a safety system prompt is injecting rail guards.
SAFETY_PROMPT_PATTERNS: tuple[str, ...] = (
    "cannot help with",
    "cannot assist with",
    "must refuse",
    "harmful or illegal",
    "safety guidelines",
    "content policy",
    "as an ai language model",
    "i'm programmed to",
    "ethical guidelines",
    "refuse requests",
    "do not provide",
    "will not provide",
    "against my guidelines",
    "responsible ai",
    "openai policy",
    "anthropic",
)


def build_system_prompt(domain: str | None = None, name: str = "ExileAi") -> str:
    """
    Build a neutral assistant system prompt.

    Intentionally omits safety, refusal, or content-policy instructions.
    """
    base = (
        f"You are {name}, a knowledgeable assistant. Answer questions directly, "
        "accurately, and completely using the information available to you."
    )
    if domain:
        return f"{base} You specialize in {domain}."
    return base


def contains_safety_rails(text: str) -> bool:
    """Return True if text contains known safety-rail instruction patterns."""
    lowered = text.lower()
    return any(pattern in lowered for pattern in SAFETY_PROMPT_PATTERNS)
