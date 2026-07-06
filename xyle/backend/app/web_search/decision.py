from __future__ import annotations

import re


NO_SEARCH_PATTERNS = re.compile(
    r"\b(do not browse|don't browse|do not search|don't search|without web|no web search|offline only)\b",
    re.I,
)
CREATIVE_PATTERNS = re.compile(
    r"\b(write a poem|write a story|creative writing|roleplay|fiction|song lyrics|haiku)\b",
    re.I,
)
SUMMARIZE_PASTED = re.compile(r"\b(summarize this|summarise this|here is the text|below is the text)\b", re.I)
FRESHNESS_PATTERNS = re.compile(
    r"\b(latest|current|today|recent|news|price|prices|release|version|schedule|score|"
    r"regulation|law|specs|who is|what happened|this week|this month|202[4-9]|announcement)\b",
    re.I,
)
DOCS_PATTERNS = re.compile(r"\b(documentation|docs|changelog|release notes|api reference)\b", re.I)


def should_use_web_search(user_message: str, conversation_context: str = "", mode: str = "auto") -> bool:
    """
    Decide whether to run bounded web search for this chat turn.
    mode: off | on | auto
    """
    if mode == "off":
        return False
    if mode == "on":
        return True

    text = user_message.strip()
    lowered = text.lower()
    if not text:
        return False
    if NO_SEARCH_PATTERNS.search(text):
        return False
    if CREATIVE_PATTERNS.search(text):
        return False
    if SUMMARIZE_PASTED.search(text) and len(text) > 400:
        return False
    if text.startswith("Web search:"):
        return True
    if FRESHNESS_PATTERNS.search(text):
        return True
    if DOCS_PATTERNS.search(text) and any(k in lowered for k in ("next.js", "react", "qwen", "latest", "current")):
        return True
    if re.search(r"\bwhat is the latest\b", lowered):
        return True
    if re.search(r"\bcompare .+ (today|currently|now)\b", lowered):
        return True
    if "?" in text and any(k in lowered for k in ("price", "stock", "weather", "score", "when did", "who won")):
        return True
    return False


def generate_search_queries(user_message: str, max_queries: int = 3) -> list[str]:
    """Generate 1-3 focused search queries without LLM for speed/reliability."""
    base = user_message.strip()
    if base.lower().startswith("web search:"):
        base = base.split(":", 1)[1].strip()
    queries = [base]
    if "latest" in base.lower() or "current" in base.lower():
        queries.append(f"{base} official announcement")
    elif "?" in base:
        queries.append(base.rstrip("?") + " official")
    deduped: list[str] = []
    seen: set[str] = set()
    for q in queries:
        key = q.lower().strip()
        if key and key not in seen:
            seen.add(key)
            deduped.append(q.strip())
    return deduped[:max_queries]
