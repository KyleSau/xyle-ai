from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class VerificationResult:
    verdict: str
    confidence_explanation: str
    sources_checked_count: int = 0
    primary_source_available: bool = False
    evidence: list[dict[str, Any]] = field(default_factory=list)
    search_queries: list[str] = field(default_factory=list)


def normalize_verdict(raw: str) -> str:
    cleaned = raw.strip().lower().replace(" ", "_").replace("-", "_")
    aliases = {
        "verified": "verified",
        "likely": "likely_true",
        "likely_true": "likely_true",
        "partial": "partially_confirmed",
        "partially_confirmed": "partially_confirmed",
        "disputed": "disputed",
        "unverified": "single_source_unverified",
        "single_source": "single_source_unverified",
        "single_source_unverified": "single_source_unverified",
        "false": "false_or_misleading",
        "misleading": "false_or_misleading",
        "false_or_misleading": "false_or_misleading",
        "opinion": "opinion_not_fact_checkable",
        "opinion_not_fact_checkable": "opinion_not_fact_checkable",
    }
    return aliases.get(cleaned, "single_source_unverified")


def map_verdict_to_news_confidence(verdict: str) -> str:
    mapping = {
        "verified": "confirmed",
        "likely_true": "likely_true",
        "partially_confirmed": "partially_confirmed",
        "disputed": "disputed",
        "single_source_unverified": "single_source_unverified",
        "false_or_misleading": "false",
        "opinion_not_fact_checkable": "single_source_unverified",
    }
    return mapping.get(verdict, "single_source_unverified")
