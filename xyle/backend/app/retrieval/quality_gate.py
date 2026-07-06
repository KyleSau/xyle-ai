"""Retrieval quality gate.

Runs after generation, before the answer is returned, to catch retrieval
dishonesty / gaps:

1. User requested current info but no search was run and no reason was given.
2. User requested a link/profile review but the source was not accessed and the
   answer pretends it was.
3. The answer cites mock/example sources.
4. A cached source is stale but presented as current.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.retrieval.evidence import EvidencePack
from app.retrieval.router import RetrievalDecision

_MOCK_CITATION_RE = re.compile(r"(example\.org|example\.com|mock source|placeholder source)", re.I)
_CLAIMS_ACCESS_RE = re.compile(
    r"\b(i (?:visited|opened|checked|reviewed|read|looked at|browsed|accessed|"
    r"pulled up)|(?:his|her|their) (?:linkedin|profile|page) shows|according to "
    r"(?:his|her|their) (?:linkedin|profile)|on (?:his|her|their) (?:linkedin|profile))\b",
    re.I,
)
_CLAIMS_CURRENT_RE = re.compile(
    r"\b(as of (?:today|now)|currently|right now|the latest|most recent|up to date|"
    r"at present|these days)\b",
    re.I,
)


@dataclass
class RetrievalGateResult:
    passed: bool
    problems: list[str] = field(default_factory=list)
    severity: str = "ok"  # ok | warn | fail

    def to_dict(self) -> dict[str, Any]:
        return {"passed": self.passed, "problems": self.problems, "severity": self.severity}


_MOCK_DOMAIN_RE = re.compile(r"example\.org|example\.com|example\.net", re.I)


def check_retrieval_quality(
    *,
    answer: str,
    decision: RetrievalDecision,
    evidence: EvidencePack,
    mock_active: bool = False,
    search_unavailable: bool = False,
    valid_source_count: int | None = None,
    warned_unavailable: bool = False,
) -> RetrievalGateResult:
    problems: list[str] = []
    text = answer or ""

    # Rule 1: requested current info but no search run.
    if decision.freshnessRequired in {"medium", "high"} and decision.shouldUseWebSearch:
        searched = any(s.results_count > 0 for s in evidence.webSearchesRun)
        used_cache = bool(evidence.cachedSourcesUsed)
        failed = bool(evidence.failedAccessAttempts) or any(
            s.results_count == 0 for s in evidence.webSearchesRun
        )
        # search_unavailable / mock_active count as a stated reason (handled by 3d).
        if not searched and not used_cache and not failed and not search_unavailable and not mock_active:
            problems.append(
                "User requested current information but no web search was run and no reason was given."
            )

    # Rule 2: asked to review a link/profile but nothing was accessed, yet the
    # answer pretends it was.
    if decision.shouldOpenUrls or decision.shouldUseBrowserAgent:
        accessed = any(u.status in {"opened", "cached"} for u in evidence.urlsOpened) or any(
            b.status == "succeeded" for b in evidence.browserAgentStatus
        )
        if not accessed and _CLAIMS_ACCESS_RE.search(text):
            problems.append(
                "Answer claims to have reviewed a link/profile, but no source was actually accessed."
            )

    # Rule 3: cites mock/example sources.
    if _MOCK_CITATION_RE.search(text):
        problems.append("Answer cites a mock/example source (example.org/example.com).")

    # Rule 3b: source cards / evidence include mock sources presented as real.
    mock_in_evidence = any(_MOCK_DOMAIN_RE.search(u.url or "") for u in evidence.urlsOpened) or any(
        _MOCK_DOMAIN_RE.search(c.url or "") for c in evidence.cachedSourcesUsed
    )
    if mock_in_evidence:
        problems.append("Source list includes a mock/placeholder source presented as real.")

    # Rule 3c: claims to have found sources but none were valid.
    if valid_source_count == 0 and re.search(r"\b(i found|found \d+ sources?|according to (?:the )?sources?|the sources (?:say|show|indicate))\b", text, re.I):
        problems.append("Answer claims sources were found, but no valid real sources were retrieved.")

    # Rule 3d: current info requested, search unavailable, no honest warning given.
    if (
        decision.freshnessRequired in {"medium", "high"}
        and (search_unavailable or mock_active)
        and _CLAIMS_CURRENT_RE.search(text)
    ):
        has_caveat = re.search(
            r"\b(could ?n'?t access|unable to|not able to|no (?:real )?web search|"
            r"web search (?:is )?(?:un)?available|may be outdated|out of date|"
            r"from (?:my )?(?:training|knowledge)|as of my last)\b",
            text,
            re.I,
        )
        if not has_caveat:
            problems.append(
                "Answer implies live/current info, but real search was unavailable and no warning was given."
            )

    # Rule 4: stale cached source presented as current.
    has_stale = any(c.isStale for c in evidence.cachedSourcesUsed)
    only_stale_or_cache_evidence = bool(evidence.cachedSourcesUsed) and not any(
        s.results_count > 0 for s in evidence.webSearchesRun
    )
    if has_stale and only_stale_or_cache_evidence and _CLAIMS_CURRENT_RE.search(text):
        problems.append(
            "Answer presents a stale cached source as current information."
        )

    severity = "fail" if problems else "ok"
    return RetrievalGateResult(passed=not problems, problems=problems, severity=severity)
