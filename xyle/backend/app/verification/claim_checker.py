from __future__ import annotations

from typing import Any

from app.verification.confidence import VerificationResult, normalize_verdict
from app.verification.evidence_extractor import extract_evidence_snippets
from app.verification.search import search_for_claim
from app.web_search.fetcher import WebFetcher


async def verify_claim(
    claim: str,
    *,
    context: str = "",
    preferred_source_types: list[str] | None = None,
) -> VerificationResult:
    """Shared claim checker for news and video products."""
    claim = claim.strip()
    if not claim:
        return VerificationResult(
            verdict="single_source_unverified",
            confidence_explanation="Empty claim — nothing to verify.",
        )

    lowered = claim.lower()
    opinion_markers = ("i think", "in my opinion", "should", "probably", "maybe", "feel like")
    if any(m in lowered for m in opinion_markers) or claim.endswith("?"):
        return VerificationResult(
            verdict="opinion_not_fact_checkable",
            confidence_explanation="This reads as opinion or speculation, not a checkable factual claim.",
        )

    search = await search_for_claim(claim, context=context)
    fetcher = WebFetcher()
    evidence: list[dict[str, Any]] = []
    supporting = 0
    contradicting = 0
    primary = 0

    for hit in search.results[:4]:
        page = await fetcher.read_url(hit.url)
        if not page.cleanedText:
            continue
        snippets = extract_evidence_snippets(page.cleanedText, claim)
        if not snippets:
            continue
        tier = _source_tier(hit.url, preferred_source_types or [])
        if tier >= 4:
            primary += 1
        relation = _supports_or_contradicts(snippets[0], claim)
        if relation == "supports":
            supporting += 1
        elif relation == "contradicts":
            contradicting += 1
        evidence.append(
            {
                "url": hit.url,
                "title": hit.title,
                "quote": snippets[0],
                "relation": relation,
                "source_tier": tier,
            }
        )

    verdict, explanation = _score_verdict(
        claim,
        supporting=supporting,
        contradicting=contradicting,
        primary=primary,
        sources_checked=len(evidence),
    )
    return VerificationResult(
        verdict=verdict,
        confidence_explanation=explanation,
        sources_checked_count=len(evidence),
        primary_source_available=primary > 0,
        evidence=evidence,
        search_queries=search.queries,
    )


def _source_tier(url: str, preferred: list[str]) -> int:
    lowered = url.lower()
    if any(x in lowered for x in (".gov", "who.int", "un.org", "europa.eu")):
        return 5
    if any(x in lowered for x in ("reuters.com", "apnews.com", "bbc.co", "npr.org")):
        return 5
    if "official" in preferred and ".gov" in lowered:
        return 5
    return 3


def _supports_or_contradicts(snippet: str, claim: str) -> str:
    neg = ("false", "incorrect", "misleading", "debunk", "no evidence", "denied", "refuted")
    if any(w in snippet.lower() for w in neg):
        return "contradicts"
    return "supports"


def _score_verdict(
    claim: str,
    *,
    supporting: int,
    contradicting: int,
    primary: int,
    sources_checked: int,
) -> tuple[str, str]:
    if sources_checked == 0:
        return (
            "single_source_unverified",
            "No corroborating web sources were retrieved. Treat as unverified.",
        )
    if contradicting >= 2 and supporting <= 1:
        return (
            normalize_verdict("disputed"),
            "Multiple retrieved sources conflict with or challenge this claim.",
        )
    if contradicting >= 1 and supporting >= 1:
        return (
            normalize_verdict("disputed"),
            "Sources both support and challenge elements of this claim.",
        )
    if supporting >= 2 and primary >= 1:
        return (
            normalize_verdict("verified"),
            "Corroborated across multiple sources including higher-credibility publishers.",
        )
    if supporting >= 2:
        return (
            normalize_verdict("likely_true"),
            "Supported by multiple independent sources, though primary confirmation may be limited.",
        )
    if supporting == 1:
        return (
            normalize_verdict("partially_confirmed"),
            "Only limited corroboration found. More reporting may be needed.",
        )
    return (
        normalize_verdict("single_source_unverified"),
        "Insufficient evidence retrieved to assess this claim confidently.",
    )
