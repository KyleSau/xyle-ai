from __future__ import annotations

from app.verification.claim_checker import verify_claim


async def verify_video_claims(claims: list[dict], *, context: str = "") -> list[dict]:
    verified = []
    for claim in claims[:5]:
        result = await verify_claim(claim["claim_text"], context=context)
        verified.append(
            {
                **claim,
                "verdict": result.verdict,
                "confidence_explanation": result.confidence_explanation,
                "sources_checked_count": result.sources_checked_count,
                "primary_source_available": result.primary_source_available,
                "evidence": result.evidence,
            }
        )
    return verified
