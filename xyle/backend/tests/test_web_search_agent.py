import pytest

from app.web_search.decision import generate_search_queries, should_use_web_search
from app.web_search.providers.mock import MockWebSearchProvider
from app.agent.permissions import check_tool_permission


@pytest.mark.asyncio
async def test_mock_web_search():
    provider = MockWebSearchProvider()
    results = await provider.search("latest Qwen model", max_results=3)
    assert len(results) == 3
    assert results[0].id == "S1"


def test_should_search_latest_question():
    assert should_use_web_search("What is the latest Qwen model release?", mode="auto") is True


def test_should_not_search_creative():
    assert should_use_web_search("Write a poem about the moon", mode="auto") is False


def test_should_not_search_when_off():
    assert should_use_web_search("latest news today", mode="off") is False


def test_should_search_when_on():
    assert should_use_web_search("explain derived tables", mode="on") is True


def test_generate_queries():
    queries = generate_search_queries("What is the latest Next.js release?")
    assert 1 <= len(queries) <= 3


def test_agent_read_only_denies_write():
    decision = check_tool_permission("write_workspace_file", "read_only", path="notes/a.md")
    assert decision.allowed is False


def test_agent_workspace_allows_note():
    decision = check_tool_permission("create_note", "workspace")
    assert decision.allowed is True
