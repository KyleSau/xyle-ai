from __future__ import annotations

import re


def extract_claims_from_text(text: str, *, max_claims: int = 8) -> list[dict]:
    if not text:
        return []
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) > 35]
    claims = []
    for sentence in sentences[: max_claims * 2]:
        lowered = sentence.lower()
        if any(w in lowered for w in ("subscribe", "like and", "click here")):
            continue
        claim_type = "fact"
        if any(w in lowered for w in ("will", "going to", "predict")):
            claim_type = "prediction"
        if any(w in lowered for w in ("should", "i think", "in my opinion")):
            claim_type = "opinion"
        claims.append(
            {
                "claim_text": sentence[:400],
                "claim_type": claim_type,
                "transcript_evidence": sentence[:400],
            }
        )
        if len(claims) >= max_claims:
            break
    return claims
