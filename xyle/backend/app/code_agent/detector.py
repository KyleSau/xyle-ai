from __future__ import annotations

from app.reasoning_effort import ReasoningEffort

CODE_VERBS = (
    "implement",
    "build",
    "fix",
    "refactor",
    "add",
    "create",
    "write",
    "update",
    "patch",
    "debug",
    "compile",
    "typecheck",
)

CODE_NOUNS = (
    "code",
    "function",
    "component",
    "module",
    "api",
    "endpoint",
    "typescript",
    "javascript",
    "python",
    "react",
    "next.js",
    "npm",
    "pytest",
    "test",
    "bug",
    "error",
)


def should_use_code_agent(message: str, effort: ReasoningEffort) -> bool:
    if effort == ReasoningEffort.FAST:
        return False
    lowered = message.lower()
    has_verb = any(v in lowered for v in CODE_VERBS)
    has_noun = any(n in lowered for n in CODE_NOUNS)
    return has_verb and has_noun
