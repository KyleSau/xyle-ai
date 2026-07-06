from __future__ import annotations

from app.verification.claim_checker import verify_claim
from app.verification.confidence import map_verdict_to_news_confidence


async def verify_story_claims(claims: list[dict], *, context: str = "") -> list[dict]:
    verified = []
    for claim in claims[:3]:
        result = await verify_claim(claim["claim_text"], context=context)
        verified.append(
            {
                **claim,
                "confidence": map_verdict_to_news_confidence(result.verdict),
                "confidence_explanation": result.confidence_explanation,
                "primary_source_available": result.primary_source_available,
                "evidence": result.evidence,
            }
        )
    return verified
