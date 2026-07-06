"""Targeted search-query generation.

The raw user message is a poor search query. This module pulls salient entities
(people, organizations, roles, technologies, URLs) out of the request and any
uploaded-file text, then composes a small set of concise, high-signal queries.

Everything here is deterministic (no LLM) for speed and reliability.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

URL_RE = re.compile(r"https?://[^\s)>\]}\"']+", re.I)
BARE_URL_RE = re.compile(
    r"\b((?:[\w-]+\.)+(?:com|org|net|io|ai|dev|gov|edu|co|app|news)(?:/[^\s)>\]}\"']*)?)",
    re.I,
)

# Multi-word proper names: 2-3 consecutive capitalized tokens.
NAME_RE = re.compile(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\b")

ROLE_RE = re.compile(
    r"\b((?:senior|staff|principal|lead|junior|applied|chief)?\s*"
    r"(?:software|ai|ml|machine learning|data|backend|frontend|full[- ]?stack|cloud|devops|security|platform|research)?\s*"
    r"(?:engineer|developer|scientist|architect|manager|designer|analyst|researcher|consultant))\b",
    re.I,
)

TECH_LEXICON = [
    "RAG", "MCP", "LLM", "LLMs", "tool calling", "agents", "agentic", "fine-tuning",
    "embeddings", "vector database", "Next.js", "React", "TypeScript", "Python",
    "FastAPI", "PyTorch", "TensorFlow", "Kubernetes", "Docker", "LangChain",
    "transformers", "diffusion", "prompt engineering", "vLLM", "Ollama",
]

# Common capitalized words that are not organizations.
_STOPWORD_CAPS = {
    "I", "The", "This", "That", "These", "Those", "He", "She", "They", "We",
    "You", "It", "My", "His", "Her", "Their", "Our", "A", "An", "And", "But",
    "Or", "If", "So", "Would", "Could", "Should", "Can", "Will", "Do", "Does",
    "Is", "Are", "Was", "Were", "Go", "Check", "Look", "Open", "Review", "Please",
    "What", "When", "Where", "Who", "Why", "How",
}


def current_year() -> int:
    return datetime.now(timezone.utc).year


@dataclass
class Entities:
    names: list[str] = field(default_factory=list)
    organizations: list[str] = field(default_factory=list)
    roles: list[str] = field(default_factory=list)
    technologies: list[str] = field(default_factory=list)
    urls: list[str] = field(default_factory=list)

    def flat(self) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for item in [*self.names, *self.organizations, *self.roles, *self.technologies]:
            key = item.lower()
            if key not in seen:
                seen.add(key)
                out.append(item)
        return out


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        cleaned = item.strip()
        key = cleaned.lower()
        if cleaned and key not in seen:
            seen.add(key)
            out.append(cleaned)
    return out


def extract_urls(text: str) -> list[str]:
    if not text:
        return []
    urls = list(URL_RE.findall(text))
    for bare in BARE_URL_RE.findall(text):
        candidate = bare if isinstance(bare, str) else bare[0]
        # Skip things already captured as full URLs.
        if not any(candidate in u for u in urls):
            urls.append(f"https://{candidate}" if not candidate.startswith("http") else candidate)
    return _dedupe(urls)


def extract_entities(text: str, extra_text: str = "") -> Entities:
    """Extract salient entities from the user message plus optional file text."""
    combined = f"{text}\n{extra_text}".strip()
    if not combined:
        return Entities()

    urls = extract_urls(combined)

    names = _dedupe(NAME_RE.findall(combined))

    # Organizations: standalone capitalized tokens not part of a detected name and
    # not common words. Names take priority.
    name_tokens = {tok for n in names for tok in n.split()}
    org_candidates: list[str] = []
    for token in re.findall(r"\b[A-Z][A-Za-z0-9&.\-]{2,}\b", text):
        if token in _STOPWORD_CAPS or token in name_tokens:
            continue
        org_candidates.append(token)

    roles = _dedupe(
        re.sub(r"\s+", " ", m).strip()
        for m in ROLE_RE.findall(text)
        if m and m.strip()
    )

    lowered = combined.lower()
    technologies = [tech for tech in TECH_LEXICON if tech.lower() in lowered]

    return Entities(
        names=names,
        organizations=_dedupe(org_candidates),
        roles=[r for r in roles if len(r) > 3],
        technologies=_dedupe(technologies),
        urls=urls,
    )


def _quote(value: str) -> str:
    return f'"{value}"'


_TOURNAMENTS = {
    "world cup": "FIFA World Cup",
    "champions league": "UEFA Champions League",
    "premier league": "Premier League",
    "super bowl": "Super Bowl",
    "nba": "NBA",
    "nfl": "NFL",
    "mlb": "MLB",
    "nhl": "NHL",
    "olympics": "Olympics",
    "grand prix": "F1 Grand Prix",
    "f1": "Formula 1",
    "uefa": "UEFA",
    "la liga": "La Liga",
}


def plan_sports_queries(user_message: str, max_queries: int = 4) -> list[str]:
    """Concise, official-source-leaning queries for sports schedules/scores."""
    lowered = (user_message or "").lower()
    now = datetime.now(timezone.utc)
    # Avoid platform-specific strftime flags (e.g. %-d); strip a leading zero day.
    today = f"{now.strftime('%B')} {now.day} {now.year}"

    tournament = ""
    for key, label in _TOURNAMENTS.items():
        if key in lowered:
            tournament = label
            break

    subject = tournament or "today's matches"
    queries = [
        f"{subject} fixtures today" if tournament else "sports fixtures today",
        f"{subject} schedule {today}".strip(),
        f"{subject} matches today ESPN" if tournament else "matches today ESPN",
    ]
    if tournament:
        queries.append(f"{subject} today site:espn.com OR site:fifa.com")
    return _dedupe(queries)[:max_queries]


def plan_queries(
    user_message: str,
    entities: Entities | None = None,
    *,
    profile_intent: bool = False,
    task_type: str = "general",
    max_queries: int = 4,
) -> list[str]:
    """Compose concise targeted queries. Never returns the raw full message."""
    if task_type == "sports_schedule":
        return plan_sports_queries(user_message, max_queries=max_queries)
    entities = entities or extract_entities(user_message)
    year = current_year()
    queries: list[str] = []

    primary_name = entities.names[0] if entities.names else ""
    primary_org = entities.organizations[0] if entities.organizations else ""
    primary_role = entities.roles[0] if entities.roles else ""
    tech = entities.technologies[:4]

    # Profile / person lookups.
    if primary_name and (profile_intent or primary_org):
        if profile_intent:
            base = f'site:linkedin.com/in {_quote(primary_name)}'
            if primary_org:
                base += f" {_quote(primary_org)}"
            queries.append(base)
        person_q = _quote(primary_name)
        if primary_org:
            person_q += f" {_quote(primary_org)}"
        if tech:
            person_q += f" {_quote(tech[0])}"
        queries.append(person_q)

    # Role + market query.
    if primary_role:
        role_q = _quote(primary_role.title())
        if tech:
            role_q += " " + " ".join(tech[:3])
        role_q += f" {year}"
        queries.append(role_q)
        market_q = f'{_quote(primary_role.title())} job market'
        if tech:
            market_q += " " + " ".join(tech[:3])
        market_q += f" {year}"
        queries.append(market_q)

    # Technology-focused fallback.
    if not queries and tech:
        queries.append(" ".join(tech[:4]) + f" {year}")

    # Keyword fallback derived from the message (never the raw full message).
    if not queries:
        queries.append(_keyword_query(user_message, year))

    return _dedupe(queries)[:max_queries]


_FILLER = {
    "would", "you", "say", "this", "is", "the", "a", "an", "good", "in", "to",
    "go", "his", "her", "their", "please", "could", "can", "do", "i", "me", "my",
    "what", "about", "of", "and", "or", "for", "with", "on", "at", "it", "that",
    "review", "check", "look", "open", "tell", "give", "show", "how", "are",
    "current", "currently", "now", "today",
}


def _keyword_query(user_message: str, year: int) -> str:
    base = user_message.strip()
    if base.lower().startswith("web search:"):
        base = base.split(":", 1)[1].strip()
    tokens = re.findall(r"[A-Za-z0-9.+#\-]+", base)
    kept = [t for t in tokens if t.lower() not in _FILLER and len(t) > 1]
    query = " ".join(kept[:8]).strip()
    return query or base[:120]
