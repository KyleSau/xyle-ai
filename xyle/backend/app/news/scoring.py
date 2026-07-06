from __future__ import annotations

import re

from app.news.sources.base import RawArticle
from app.news.store import load_yaml

NOISE_PATTERNS = [
    r"\bcelebrity\b",
    r"\bkardashian\b",
    r"\bgossip\b",
    r"\bviral tweet\b",
    r"\btiktok drama\b",
]

IMPACT_PATTERNS = [
    r"\bwar\b",
    r"\bconflict\b",
    r"\bsanction\b",
    r"\binflation\b",
    r"\binterest rate\b",
    r"\bjobs report\b",
    r"\bhousing\b",
    r"\bai model\b",
    r"\bopenai\b",
    r"\bnvidia\b",
    r"\belection\b",
    r"\bsupreme court\b",
]


def score_article(article: RawArticle, *, source_count: int = 1) -> dict:
    prefs = load_yaml("news_preferences.yaml")
    text = f"{article.title} {article.summary}".lower()
    noise = _noise_score(text)
    impact = _impact_score(text)
    source_quality = min(1.0, article.credibility_tier / 5.0)
    evidence = min(1.0, 0.35 + 0.15 * source_count + 0.2 * source_quality)
    importance = min(1.0, 0.45 * impact + 0.25 * source_quality + 0.2 * min(source_count / 3, 1) + 0.1 * (1 - noise))
    rejection = None
    if noise >= 0.7:
        rejection = "Filtered as low-impact/noise content"
    return {
        "importance_score": round(importance, 3),
        "user_relevance_score": round(0.5 * impact + 0.3 * source_quality, 3),
        "global_impact_score": round(impact, 3),
        "novelty_score": round(0.6, 3),
        "noise_score": round(noise, 3),
        "source_quality_score": round(source_quality, 3),
        "evidence_strength_score": round(evidence, 3),
        "rejection_reason": rejection,
    }


def _noise_score(text: str) -> float:
    hits = sum(1 for p in NOISE_PATTERNS if re.search(p, text))
    return min(1.0, hits * 0.35)


def _impact_score(text: str) -> float:
    hits = sum(1 for p in IMPACT_PATTERNS if re.search(p, text))
    return min(1.0, 0.25 + hits * 0.15)
