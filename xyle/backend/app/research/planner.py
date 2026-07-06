from __future__ import annotations

from pydantic import ValidationError

from app.providers.base import ModelProvider
from app.research.llm import llm_json
from app.research.schema import ResearchPlanData, SourcePreferences


PLANNER_SYSTEM = (
    "You are a research planner. Given the user's question, create a concise research plan. "
    "Return JSON only."
)


async def create_research_plan(
    provider: ModelProvider,
    query: str,
    depth: str,
    source_preferences: SourcePreferences | dict,
    *,
    model: str | None = None,
) -> ResearchPlanData:
    prefs = source_preferences if isinstance(source_preferences, SourcePreferences) else SourcePreferences(**source_preferences)
    user = (
        f"Research question: {query}\n"
        f"Depth: {depth}\n"
        f"Source preferences: {prefs.model_dump()}\n\n"
        "Return JSON with keys:\n"
        "- objective\n"
        "- assumptions (array of strings)\n"
        "- subquestions (array of strings)\n"
        "- search_queries (array of specific diverse queries)\n"
        "- source_preferences (object)\n"
        "- expected_output_format\n\n"
        "Make search queries specific and diverse.\n"
        "Prefer primary/official sources when appropriate.\n"
        "Do not answer the question yet."
    )
    raw = await llm_json(provider, system=PLANNER_SYSTEM, user=user, model=model, max_tokens=1200)
    try:
        return ResearchPlanData.model_validate(raw)
    except ValidationError:
        return ResearchPlanData(
            objective=query,
            assumptions=[],
            subquestions=[query],
            search_queries=[query, f"{query} official documentation", f"{query} comparison tradeoffs"],
            source_preferences=prefs.model_dump(),
            expected_output_format="Structured research report with citations",
        )
