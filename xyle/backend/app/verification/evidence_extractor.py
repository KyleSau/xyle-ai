from __future__ import annotations

import re


def generate_search_queries(claim: str, context: str = "") -> list[str]:
    claim = claim.strip()
    if not claim:
        return []
    queries = [claim[:180]]
    # Strip opinion markers
    if any(w in claim.lower() for w in ("i think", "probably", "maybe", "should")):
        return queries
    # Add fact-check style query
    queries.append(f"fact check {claim[:120]}")
    if context:
        queries.append(f"{claim[:80]} {context[:60]}".strip())
    # Dedupe
    seen: set[str] = set()
    out: list[str] = []
    for q in queries:
        key = q.lower()
        if key not in seen:
            seen.add(key)
            out.append(q)
    return out[:3]


def extract_evidence_snippets(text: str, claim: str, *, max_snippets: int = 3) -> list[str]:
    if not text:
        return []
    sentences = re.split(r"(?<=[.!?])\s+", text)
    claim_tokens = {t for t in re.findall(r"[a-z0-9]{4,}", claim.lower())}
    scored: list[tuple[int, str]] = []
    for sentence in sentences:
        tokens = {t for t in re.findall(r"[a-z0-9]{4,}", sentence.lower())}
        overlap = len(claim_tokens & tokens)
        if overlap >= 2:
            scored.append((overlap, sentence.strip()[:400]))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [s for _, s in scored[:max_snippets]]
