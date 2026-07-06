from __future__ import annotations

from pydantic import ValidationError

from app.providers.base import ModelProvider
from app.research.llm import llm_json
from app.research.schema import ExtractedNote


def _chunk_text(text: str, chunk_size: int = 6000, overlap: int = 400) -> list[str]:
    if len(text) <= chunk_size:
        return [text]
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        chunks.append(text[start:end])
        if end >= len(text):
            break
        start = max(0, end - overlap)
    return chunks


NOTE_SYSTEM = "You extract research notes from sources. Return JSON array only."


async def extract_notes_from_source(
    provider: ModelProvider,
    *,
    query: str,
    title: str,
    url: str,
    cleaned_text: str,
    model: str | None = None,
) -> list[ExtractedNote]:
    if not cleaned_text.strip():
        return []

    notes: list[ExtractedNote] = []
    seen_claims: set[str] = set()

    for chunk in _chunk_text(cleaned_text):
        user = (
            f"User research question:\n{query}\n\n"
            f"Source:\nTitle: {title}\nURL: {url}\nText:\n{chunk}\n\n"
            "Return JSON array only. Each item:\n"
            '{"claim":"...", "summary":"...", "quote":"...", "confidence":"low|medium|high", "relevance_score":0-1}\n\n'
            "Rules:\n"
            "- Extract only claims supported by the source text.\n"
            "- Do not invent facts.\n"
            "- Prefer concrete facts, numbers, dates, names, and definitions.\n"
            "- If the source is not relevant, return []."
        )
        try:
            raw = await llm_json(provider, system=NOTE_SYSTEM, user=user, model=model, max_tokens=1500)
        except ValueError:
            continue
        if not isinstance(raw, list):
            continue
        for item in raw:
            try:
                note = ExtractedNote.model_validate(item)
            except ValidationError:
                continue
            key = note.claim.strip().lower()
            if not key or key in seen_claims:
                continue
            seen_claims.add(key)
            notes.append(note)
    return notes
