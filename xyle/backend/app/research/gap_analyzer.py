from __future__ import annotations

from pydantic import ValidationError

from app.providers.base import ModelProvider
from app.research.llm import llm_json
from app.research.schema import GapAnalysisResult, ResearchPlanData


GAP_SYSTEM = (
    "You analyze research progress and identify gaps. Return JSON only with keys: "
    "unanswered_subquestions, contradictions, claims_needing_sources, additional_search_queries, enough_evidence."
)


async def analyze_gaps(
    provider: ModelProvider,
    *,
    query: str,
    plan: ResearchPlanData,
    notes_summary: str,
    model: str | None = None,
) -> GapAnalysisResult:
    user = (
        f"Research question: {query}\n\n"
        f"Plan objective: {plan.objective}\n"
        f"Subquestions: {plan.subquestions}\n\n"
        f"Extracted notes summary:\n{notes_summary[:12000]}\n\n"
        "Given the research question, current plan, and extracted notes:\n"
        "1. What important subquestions remain unanswered?\n"
        "2. Are there contradictions?\n"
        "3. What claims need better sources?\n"
        "4. What additional search queries should we run?\n"
        "5. Set enough_evidence true if no further searching is needed.\n"
        "Return JSON only."
    )
    try:
        raw = await llm_json(provider, system=GAP_SYSTEM, user=user, model=model, max_tokens=1200)
        return GapAnalysisResult.model_validate(raw)
    except (ValidationError, ValueError):
        return GapAnalysisResult(
            unanswered_subquestions=[],
            contradictions=[],
            claims_needing_sources=[],
            additional_search_queries=[],
            enough_evidence=True,
        )
