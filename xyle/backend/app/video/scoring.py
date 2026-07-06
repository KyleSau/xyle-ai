from __future__ import annotations

from typing import Any


def crap_label(percentage: int) -> str:
    if percentage <= 20:
        return "Mostly Not Crap"
    if percentage <= 45:
        return "Some Crap"
    if percentage <= 75:
        return "Mostly Crap"
    return "Maximum Crap"


def compute_crap_meter(
    *,
    verifications: list[dict],
    comment_stats: dict[str, Any],
    metadata: dict[str, Any],
    transcript_source: str,
) -> dict[str, Any]:
    falseish = sum(
        1 for v in verifications if v.get("verdict") in {"false_or_misleading", "disputed", "single_source_unverified"}
    )
    verified = sum(1 for v in verifications if v.get("verdict") in {"verified", "likely_true"})
    total = max(len(verifications), 1)
    evidence_score = min(1.0, verified / total)
    reliability_score = evidence_score
    clickbait_score = _clickbait_score(metadata.get("title", ""), metadata.get("description", ""))
    ragebait_score = min(1.0, comment_stats.get("toxicity", {}).get("high", 0) / max(comment_stats.get("comments_analyzed", 1), 1))
    outdated_score = 0.2 if transcript_source == "metadata_only" else 0.05
    comment_quality = 1.0 - min(1.0, comment_stats.get("toxicity", {}).get("high", 0) / max(comment_stats.get("comments_analyzed", 1), 1) * 2)

    crap = int(
        min(
            100,
            max(
                0,
                35 * (1 - evidence_score)
                + 20 * clickbait_score
                + 15 * ragebait_score
                + 10 * outdated_score
                + 10 * (falseish / total),
            ),
        )
    )
    recommendation = "watch"
    if crap >= 76:
        recommendation = "skip"
    elif crap >= 46:
        recommendation = "skim"
    elif crap >= 21 or falseish >= 2:
        recommendation = "research_more"

    return {
        "crap_percentage": crap,
        "reliability_score": round(reliability_score, 3),
        "evidence_score": round(evidence_score, 3),
        "clickbait_score": round(clickbait_score, 3),
        "ragebait_score": round(ragebait_score, 3),
        "outdated_score": round(outdated_score, 3),
        "comment_quality_score": round(comment_quality, 3),
        "recommendation": recommendation,
        "label": crap_label(crap),
        "summary": _summary(crap, recommendation, transcript_source),
    }


def _clickbait_score(title: str, description: str) -> float:
    text = f"{title} {description or ''}".lower()
    hits = sum(1 for w in ("shocking", "you won't believe", "gone wrong", "exposed", "they don't want") if w in text)
    return min(1.0, hits * 0.35 + (0.2 if "!" in title else 0))


def _summary(crap: int, recommendation: str, transcript_source: str) -> str:
    base = f"Crap Meter {crap}% ({crap_label(crap)}). Recommendation: {recommendation.replace('_', ' ')}."
    if transcript_source == "metadata_only":
        base += " Transcript unavailable — claim checks used limited context."
    return base
