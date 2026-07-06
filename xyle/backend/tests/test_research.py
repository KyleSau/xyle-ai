import pytest

from app.research.schema import DEPTH_LIMITS, ResearchPlanData
from app.research.citations import validate_citations
from app.research.search.mock import MockSearchProvider


@pytest.mark.asyncio
async def test_mock_search_returns_results():
    provider = MockSearchProvider()
    results = await provider.search("local LLM RAG", max_results=3)
    assert len(results) == 3
    assert all(r.url for r in results)


def test_depth_limits_present():
    assert DEPTH_LIMITS["quick"]["max_rounds"] == 1
    assert DEPTH_LIMITS["exhaustive"]["max_sources_total"] == 60


def test_citation_validation():
    invalid = validate_citations("Claim [S1] and fake [S9]", {"S1"})
    assert invalid == ["S9"]


def test_research_plan_schema():
    plan = ResearchPlanData(
        objective="Test",
        search_queries=["q1", "q2"],
    )
    assert plan.objective == "Test"
    assert len(plan.search_queries) == 2
