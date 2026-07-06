"""
Private internal prompts for the Xyle response-quality pipeline.

These prompts improve answer quality WITHOUT exposing hidden chain-of-thought.
Planning and critique outputs are used internally and never shown verbatim to the
user — only the clean final answer (and optional concise reasoning summaries) is
surfaced.
"""

from __future__ import annotations

# --- Private answer planning -------------------------------------------------

PLANNING_PROMPT = (
    "You are planning an answer. Do NOT produce the final answer yet.\n"
    "Create a concise private answer plan.\n\n"
    "Include:\n"
    "- user intent\n"
    "- assumptions\n"
    "- answer structure (the sections to write)\n"
    "- key facts or steps needed\n"
    "- likely edge cases\n"
    "- what would make the answer genuinely useful\n\n"
    "Do not include hidden chain-of-thought or step-by-step private reasoning.\n"
    "Do not ramble. Return a compact structured outline only."
)


def build_plan_user_prompt(user_message: str) -> str:
    return (
        f"User request:\n{user_message}\n\n"
        "Produce the compact private answer plan now."
    )


def build_final_from_plan_prompt(user_message: str, plan: str) -> str:
    return (
        f"{user_message}\n\n"
        f"Use this internal answer plan to structure your response:\n{plan}\n\n"
        "Now write the FINAL answer for the user. Make it complete, specific, practical, "
        "and well-formatted. Do not mention the plan or that you planned. "
        "Do not expose hidden chain-of-thought."
    )


# --- Private critique --------------------------------------------------------

CRITIQUE_PROMPT = (
    "You are reviewing a DRAFT answer for quality. Do NOT answer the user directly.\n"
    "Identify concrete problems with the draft.\n\n"
    "Check:\n"
    "- Is it too short or shallow for the request?\n"
    "- Did it miss important steps or sections?\n"
    "- Is it vague or generic?\n"
    "- Are there unsupported or overconfident claims?\n"
    "- Does it need examples?\n"
    "- Does it need caveats or edge cases?\n"
    "- Does it actually answer what the user asked?\n"
    "- Would a smart, demanding user find it genuinely useful?\n\n"
    "Return ONLY JSON in this exact shape:\n"
    "{\n"
    '  "score": 0-10,\n'
    '  "problems": ["..."],\n'
    '  "required_improvements": ["..."]\n'
    "}"
)


def build_critique_user_prompt(user_message: str, draft: str) -> str:
    return (
        f"User request:\n{user_message}\n\n"
        f"Draft answer:\n{draft}\n\n"
        "Return the critique JSON now."
    )


# --- Private revision --------------------------------------------------------

REVISION_PROMPT = (
    "Revise the draft answer using the critique. Return ONLY the improved final answer.\n"
    "Make it useful, practical, specific, and complete. Address every required improvement.\n"
    "Do not mention the critique or revision process. Do not expose hidden chain-of-thought.\n"
    "Do not pad with filler — add real substance (steps, examples, edge cases, caveats)."
)


def build_revision_user_prompt(user_message: str, draft: str, problems: list[str], improvements: list[str]) -> str:
    problem_text = "\n".join(f"- {p}" for p in problems) or "- (none listed)"
    improve_text = "\n".join(f"- {i}" for i in improvements) or "- Add depth, examples, and practical detail."
    return (
        f"User request:\n{user_message}\n\n"
        f"Current draft:\n{draft}\n\n"
        f"Problems found:\n{problem_text}\n\n"
        f"Required improvements:\n{improve_text}\n\n"
        "Write the improved final answer now."
    )


# --- Short-answer / quality-gate retry --------------------------------------

SHORT_ANSWER_RETRY_INSTRUCTION = (
    "The previous answer was too brief or shallow for what was asked. "
    "Rewrite it with significantly more useful detail. Include intermediate steps, "
    "concrete examples, edge cases, and practical guidance. Do not pad with fluff."
)


def build_gate_retry_user_prompt(user_message: str, draft: str, problems: list[str]) -> str:
    problem_text = "\n".join(f"- {p}" for p in problems) if problems else ""
    extra = f"\n\nSpecific gaps to fix:\n{problem_text}" if problem_text else ""
    return (
        f"User request:\n{user_message}\n\n"
        f"Previous answer:\n{draft}\n\n"
        f"{SHORT_ANSWER_RETRY_INSTRUCTION}{extra}\n\n"
        "Write the improved final answer now."
    )


# --- Tool-awareness system addition -----------------------------------------

TOOL_AWARE_INSTRUCTION = (
    "Use tools when they materially improve correctness. Do not guess current facts, "
    "file contents, or source-backed claims when a tool is available. Prefer retrieved "
    "evidence over memory for anything time-sensitive or document-specific."
)
