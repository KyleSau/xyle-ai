from __future__ import annotations

import re

from app.news.sources.base import RawArticle


def extract_claims_from_article(article: RawArticle, *, max_claims: int = 3) -> list[dict]:
    text = f"{article.title}. {article.summary}"
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) > 30]
    claims = []
    for sentence in sentences[:max_claims]:
        claim_type = "fact"
        if any(w in sentence.lower() for w in ("will", "could", "may", "might")):
            claim_type = "prediction"
        if sentence.lower().startswith(("i ", "we ", "they should")):
            claim_type = "opinion"
        claims.append({"claim_text": sentence[:400], "claim_type": claim_type})
    return claims
