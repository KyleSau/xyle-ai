from __future__ import annotations

import re

from app.db.models import ResearchNoteRecord, ResearchSourceRecord


def build_evidence_pack(
    sources: list[ResearchSourceRecord],
    notes_by_source: dict[str, list[ResearchNoteRecord]],
) -> tuple[str, dict[str, ResearchSourceRecord]]:
    """Build compact evidence pack with [S1] labels mapped to source records."""
    lines: list[str] = []
    label_map: dict[str, ResearchSourceRecord] = {}
    for idx, source in enumerate(sources, start=1):
        label = source.label or f"S{idx}"
        label_map[label] = source
        lines.append(f"[{label}]")
        lines.append(f"Title: {source.title}")
        lines.append(f"URL: {source.url}")
        if source.publisher:
            lines.append(f"Publisher: {source.publisher}")
        lines.append("Relevant notes:")
        for note in notes_by_source.get(source.id, [])[:8]:
            lines.append(f"- {note.claim}")
            if note.quote:
                lines.append(f'  Quote: "{note.quote[:240]}"')
        lines.append("")
    return "\n".join(lines), label_map


def validate_citations(markdown: str, valid_labels: set[str]) -> list[str]:
    """Return invalid citation labels found in markdown."""
    found = set(re.findall(r"\[(S\d+)\]", markdown))
    return sorted(label for label in found if label not in valid_labels)


def build_sources_used(sources: list[ResearchSourceRecord]) -> list[dict]:
    return [
        {
            "id": s.id,
            "label": s.label,
            "title": s.title,
            "url": s.url,
            "publisher": s.publisher,
            "source_type": s.source_type,
        }
        for s in sources
    ]
