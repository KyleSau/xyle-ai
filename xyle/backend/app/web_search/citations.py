from __future__ import annotations

import re

from app.web_search.schema import SearchResult, WEB_ANSWER_INSTRUCTION, UNTRUSTED_CONTENT_BANNER


def build_evidence_pack(results: list[SearchResult], pages_read: list[dict]) -> str:
    by_id = {p.get("id"): p for p in pages_read}
    lines = [UNTRUSTED_CONTENT_BANNER, "", "Available web sources:"]
    for result in results:
        page = by_id.get(result.id, {})
        extracted = page.get("cleanedText") or page.get("excerpt") or result.snippet
        lines.extend(
            [
                f"[{result.id}]",
                f"Title: {result.title}",
                f"URL: {result.url}",
                f"Snippet: {result.snippet}",
                "Relevant extracted text:",
                extracted[:4000],
                "",
            ]
        )
    lines.append(WEB_ANSWER_INSTRUCTION)
    return "\n".join(lines)


def citations_used_in_answer(answer: str, valid_ids: set[str]) -> list[str]:
    found = set(re.findall(r"\[(S\d+)\]", answer))
    return sorted(x for x in found if x in valid_ids)
