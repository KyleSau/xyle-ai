from __future__ import annotations

import re
from collections import defaultdict

from app.news.scoring import score_article
from app.news.sources.base import RawArticle
from app.news.store import NewsStore, slugify


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]{4,}", text.lower())}


def cluster_articles(
    articles: list[RawArticle], store: NewsStore, *, job_id: str | None = None
) -> list[dict]:
    """Simple title-overlap clustering for MVP."""
    clusters: list[dict] = []
    used: set[int] = set()

    for i, article in enumerate(articles):
        if i in used:
            continue
        group = [article]
        used.add(i)
        base_tokens = _tokens(article.title)
        for j, other in enumerate(articles):
            if j in used:
                continue
            overlap = len(base_tokens & _tokens(other.title))
            if overlap >= 3 or _same_story(article.title, other.title):
                group.append(other)
                used.add(j)
        lead = group[0]
        scores = score_article(lead, source_count=len(group))
        slug = slugify(lead.title)
        cluster = store.save_cluster(
            {
                "job_id": job_id,
                "title": lead.title,
                "slug": slug,
                "category": lead.category,
                "short_summary": lead.summary[:500] if lead.summary else lead.title,
                "importance_score": scores["importance_score"],
                "user_relevance_score": scores["user_relevance_score"],
                "global_impact_score": scores["global_impact_score"],
                "novelty_score": scores["novelty_score"],
                "noise_score": scores["noise_score"],
                "source_quality_score": scores["source_quality_score"],
                "evidence_strength_score": scores["evidence_strength_score"],
                "status": "candidate" if scores["noise_score"] > 0.65 else "selected",
                "rejection_reason": scores.get("rejection_reason"),
                "story_metadata": {
                    "article_count": len(group),
                    "publishers": list({a.publisher for a in group}),
                    "hero_image_url": _hero_image(group),
                    "sources": [
                        {
                            "title": a.title,
                            "url": a.url,
                            "publisher": a.publisher,
                            "image_url": a.image_url,
                        }
                        for a in group[:6]
                    ],
                },
            }
        )
        clusters.append({"cluster": cluster, "articles": group})
    return clusters


def _hero_image(group: list[RawArticle]) -> str | None:
    for article in group:
        if article.image_url:
            return article.image_url
    return None


def _same_story(a: str, b: str) -> bool:
    a_words = set(_tokens(a))
    b_words = set(_tokens(b))
    if not a_words or not b_words:
        return False
    return len(a_words & b_words) / max(len(a_words), len(b_words)) > 0.55
