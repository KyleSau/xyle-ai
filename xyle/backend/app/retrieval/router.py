"""Automatic retrieval router.

Decides *what* retrieval Xyle needs for a given turn — uploaded files, opening
URLs, fresh web search, local RAG, cached web RAG, or a browser agent — purely
by inferring from the request. No hardcoded workflows (e.g. "resume => LinkedIn");
intent is derived from generic linguistic + entity signals.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from app.retrieval.query_planner import extract_entities, plan_queries

Freshness = Literal["none", "low", "medium", "high"]

# --- Trigger patterns -------------------------------------------------------

NO_SEARCH_RE = re.compile(
    r"\b(do not browse|don'?t browse|do not search|don'?t search|without web|"
    r"no web search|offline only|from memory)\b",
    re.I,
)

# Freshness tiers (highest match wins).
FRESHNESS_HIGH_RE = re.compile(
    r"\b(today|right now|breaking|just (?:happened|announced|released)|this morning|"
    r"as of (?:today|now)|current price|stock price|live score|happening now|this week)\b",
    re.I,
)
FRESHNESS_MED_RE = re.compile(
    r"\b(latest|current|currently|recent|recently|this month|this year|nowadays|"
    r"news|prices?|market|job market|stock|salary|salaries|regulation|regulations|"
    r"law|laws|rules?|policy|policies|release|released|version|update[ds]?|"
    r"who is|profile|company|trend|trending|202[4-9])\b",
    re.I,
)
FRESHNESS_LOW_RE = re.compile(
    r"\b(documentation|docs|changelog|release notes|api reference|how to|tutorial|"
    r"best practice|guide|compare|comparison|vs\.?|alternative)\b",
    re.I,
)

OPEN_URL_VERB_RE = re.compile(
    r"\b(go to|head to|navigate to|look at|check (?:out |his |her |their )?|"
    r"review (?:this|his|her|their|the)|open (?:this|the|up)?|visit|pull up|"
    r"see (?:this|his|her|their)|browse to|read (?:this|the))\b",
    re.I,
)

FILE_REFERENCE_RE = re.compile(
    r"\b(this|the|that|my|attached|uploaded) (resume|cv|pdf|file|files|document|"
    r"docs?|spreadsheet|sheet|image|screenshot|photo|paper|report|contract|"
    r"slides?|deck|notes?)\b",
    re.I,
)

BROWSER_TRIGGER_RE = re.compile(
    r"\b(linkedin|browse|click|log ?in|sign ?in|javascript|interact with|"
    r"navigate|fill (?:out|in)|portal|dashboard)\b",
    re.I,
)
PROFILE_DOMAIN_RE = re.compile(
    r"\b(linkedin\.com|twitter\.com|x\.com|github\.com|facebook\.com|"
    r"instagram\.com|glassdoor\.com|crunchbase\.com)\b",
    re.I,
)

CACHED_TRIGGER_RE = re.compile(
    r"\b(since (?:last|the last|my last|our last|prior|previous|the earlier)|"
    r"what(?:'s| has) changed|what changed|previously|already (?:searched|researched|found|fetched)|"
    r"earlier (?:search|digest|research|report)|the digest|update me on|"
    r"based on (?:what|the) (?:we|you) (?:found|researched|fetched))\b",
    re.I,
)

LOCAL_KNOWLEDGE_RE = re.compile(
    r"\b(my notes|our notes|the knowledge base|my docs|our docs|my files|"
    r"the document|the file|the pdf|indexed)\b",
    re.I,
)

SPORTS_SCHEDULE_RE = re.compile(
    r"\b(who(?:'s| is| are)?\s+playing|playing (?:today|tonight|tomorrow)|"
    r"game[s]?\s+(?:today|tonight|tomorrow|on)|match(?:es)?\s+(?:today|tonight|tomorrow)|"
    r"world cup|champions league|premier league|super bowl|playoffs?|grand prix|"
    r"fixtures?|kick ?off|schedule|scoreboard|score[s]?|standings|"
    r"who won|final score|on tonight)\b",
    re.I,
)


def classify_task(text: str) -> str:
    """Coarse task classification used to route retrieval/providers."""
    if SPORTS_SCHEDULE_RE.search(text or ""):
        return "sports_schedule"
    return "general"


@dataclass
class RetrievalDecision:
    shouldReadUploadedFiles: bool = False
    shouldOpenUrls: bool = False
    shouldUseWebSearch: bool = False
    shouldUseLocalRag: bool = False
    shouldUseCachedWebRag: bool = False
    shouldUseBrowserAgent: bool = False
    freshnessRequired: Freshness = "none"
    taskType: str = "general"
    entities: list[str] = field(default_factory=list)
    urls: list[str] = field(default_factory=list)
    searchQueries: list[str] = field(default_factory=list)
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _classify_freshness(text: str) -> Freshness:
    if FRESHNESS_HIGH_RE.search(text):
        return "high"
    if FRESHNESS_MED_RE.search(text):
        return "medium"
    if FRESHNESS_LOW_RE.search(text):
        return "low"
    return "none"


def _file_text(uploaded_files: list[dict[str, Any]] | None) -> str:
    if not uploaded_files:
        return ""
    parts: list[str] = []
    for f in uploaded_files:
        for key in ("text", "cleanedText", "preview", "excerpt", "filename"):
            val = f.get(key)
            if isinstance(val, str) and val.strip():
                parts.append(val)
    return "\n".join(parts)


def plan_retrieval(
    user_message: str,
    conversation_context: str = "",
    uploaded_files: list[dict[str, Any]] | None = None,
    known_links: list[str] | None = None,
) -> RetrievalDecision:
    """Infer retrieval needs from the request. Pure heuristics, no side effects."""
    text = (user_message or "").strip()
    lowered = text.lower()
    uploaded_files = uploaded_files or []
    known_links = known_links or []

    decision = RetrievalDecision()
    reasons: list[str] = []

    decision.taskType = classify_task(text)

    file_text = _file_text(uploaded_files)
    entities = extract_entities(text, file_text)
    decision.entities = entities.flat()

    # --- URLs -------------------------------------------------------------
    message_urls = entities.urls
    file_urls = extract_entities("", file_text).urls if file_text else []
    all_urls = []
    seen: set[str] = set()
    for u in [*message_urls, *known_links, *file_urls]:
        if u not in seen:
            seen.add(u)
            all_urls.append(u)
    decision.urls = all_urls

    explicit_open = bool(OPEN_URL_VERB_RE.search(text))
    if message_urls:
        decision.shouldOpenUrls = True
        reasons.append("message contains a URL")
    elif explicit_open and (file_urls or known_links):
        decision.shouldOpenUrls = True
        reasons.append("request asks to open a source and a relevant URL is available")
    elif explicit_open:
        # Wants to open something but no URL yet — flag so the coordinator can
        # find one (e.g. via search) rather than pretend it visited a page.
        decision.shouldOpenUrls = True
        reasons.append("request asks to open/visit a source")

    # --- Uploaded files ---------------------------------------------------
    if uploaded_files:
        decision.shouldReadUploadedFiles = True
        reasons.append("a file is attached to this turn")
    elif FILE_REFERENCE_RE.search(text):
        decision.shouldReadUploadedFiles = True
        reasons.append("request references an uploaded document")

    # --- Local RAG --------------------------------------------------------
    if decision.shouldReadUploadedFiles or LOCAL_KNOWLEDGE_RE.search(text):
        decision.shouldUseLocalRag = True
        reasons.append("local knowledge/files are relevant")

    # --- Freshness + web search ------------------------------------------
    freshness = _classify_freshness(text)
    no_search = bool(NO_SEARCH_RE.search(text))

    if no_search:
        decision.freshnessRequired = "none"
        reasons.append("user asked not to search the web")
    else:
        # Sports schedules/scores are inherently time-sensitive.
        if decision.taskType == "sports_schedule" and freshness == "none":
            freshness = "high"
        decision.freshnessRequired = freshness
        wants_fresh = freshness in {"low", "medium", "high"}
        # Opening an external/profile URL implies needing current web content too.
        profile_open = decision.shouldOpenUrls and (
            PROFILE_DOMAIN_RE.search(text) or any(PROFILE_DOMAIN_RE.search(u) for u in all_urls)
        )
        if wants_fresh:
            decision.shouldUseWebSearch = True
            reasons.append(f"request implies {freshness} freshness")
        elif profile_open and entities.names:
            decision.shouldUseWebSearch = True
            reasons.append("looking up a person/profile benefits from web search")

    # --- Cached web RAG ---------------------------------------------------
    if not no_search:
        if CACHED_TRIGGER_RE.search(text):
            decision.shouldUseCachedWebRag = True
            reasons.append("request refers to prior research/sources")
        elif known_links:
            decision.shouldUseCachedWebRag = True
            reasons.append("previously fetched sources may be relevant")

    # --- Browser agent ----------------------------------------------------
    profile_involved = bool(
        PROFILE_DOMAIN_RE.search(text) or any(PROFILE_DOMAIN_RE.search(u) for u in all_urls)
    )
    if not no_search:
        if BROWSER_TRIGGER_RE.search(text) or profile_involved:
            decision.shouldUseBrowserAgent = True
            reasons.append("target requires JS/login or is a profile page (browser agent)")

    # --- Search queries ---------------------------------------------------
    if decision.shouldUseWebSearch:
        profile_intent = profile_involved or bool(
            BROWSER_TRIGGER_RE.search(text) and entities.names
        )
        decision.searchQueries = plan_queries(
            text, entities, profile_intent=profile_intent,
            task_type=decision.taskType, max_queries=4,
        )

    decision.reason = "; ".join(reasons) if reasons else "no external retrieval needed"
    return decision
