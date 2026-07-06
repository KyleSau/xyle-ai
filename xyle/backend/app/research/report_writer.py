from __future__ import annotations

from pydantic import ValidationError

from app.providers.base import ModelProvider
from app.research.citations import build_evidence_pack
from app.research.llm import llm_json, llm_text
from app.db.models import ResearchNoteRecord, ResearchSourceRecord


REPORT_SYSTEM = (
    "Write a structured research report answering the user's question.\n\n"
    "Use this structure:\n"
    "# Executive Summary\n"
    "# Key Findings\n"
    "# Detailed Analysis\n"
    "# Evidence Table\n"
    "# Uncertainties and Limitations\n"
    "# Conclusion / Recommendation\n"
    "# Sources Used\n\n"
    "Rules:\n"
    "- Use clear headings.\n"
    "- Be specific and practical.\n"
    "- Cite factual claims with source IDs like [S1].\n"
    "- Only cite sources from the evidence pack.\n"
    "- Do not invent citations.\n"
    "- Mention uncertainty when sources conflict.\n"
    "- Include an evidence table when useful."
)


async def write_report(
    provider: ModelProvider,
    *,
    query: str,
    sources: list[ResearchSourceRecord],
    notes: list[ResearchNoteRecord],
    model: str | None = None,
) -> str:
    notes_by_source: dict[str, list[ResearchNoteRecord]] = {}
    for note in notes:
        notes_by_source.setdefault(note.source_id, []).append(note)

    evidence_pack, _ = build_evidence_pack(sources, notes_by_source)
    user = (
        f"User question:\n{query}\n\n"
        f"Evidence pack:\n{evidence_pack}\n\n"
        "Write the final report now."
    )
    return await llm_text(provider, system=REPORT_SYSTEM, user=user, model=model, max_tokens=4096)


VERIFY_SYSTEM = "You are a research report verifier. Return JSON only."


async def verify_report(
    provider: ModelProvider,
    *,
    report: str,
    evidence_pack: str,
    model: str | None = None,
):
    from app.research.schema import VerificationResult

    user = (
        f"Report:\n{report[:12000]}\n\n"
        f"Evidence pack:\n{evidence_pack[:12000]}\n\n"
        "Check the report against the evidence pack.\n"
        "Return JSON:\n"
        '{"unsupported_claims":[],"weak_claims":[],"contradictions":[],"recommended_edits":[]}\n\n'
        "Rules:\n"
        "- A factual claim should have a citation.\n"
        "- The cited source must actually support the claim.\n"
        "- If the report overstates certainty, recommend weaker wording."
    )
    try:
        raw = await llm_json(provider, system=VERIFY_SYSTEM, user=user, model=model, max_tokens=1200)
        return VerificationResult.model_validate(raw)
    except (ValidationError, ValueError):
        return VerificationResult()


def apply_verification_edits(report: str, verification) -> str:
    if not verification.recommended_edits and not verification.weak_claims:
        return report
    section = ["## Limitations / uncertainty"]
    if verification.weak_claims:
        section.append("The following claims may be weakly supported:")
        section.extend(f"- {c}" for c in verification.weak_claims[:8])
    if verification.unsupported_claims:
        section.append("These claims may lack sufficient support:")
        section.extend(f"- {c}" for c in verification.unsupported_claims[:8])
    if verification.contradictions:
        section.append("Potential contradictions across sources:")
        section.extend(f"- {c}" for c in verification.contradictions[:8])
    if verification.recommended_edits:
        section.append("Recommended edits:")
        section.extend(f"- {c}" for c in verification.recommended_edits[:8])
    return report.rstrip() + "\n\n" + "\n".join(section) + "\n"
