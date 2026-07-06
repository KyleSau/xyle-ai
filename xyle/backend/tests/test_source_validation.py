from __future__ import annotations

import os
import tempfile

import pytest

from app.web.source_validation import (
    is_dev_environment,
    mock_search_allowed,
    validate_source,
)
from app.retrieval.router import classify_task, plan_retrieval
from app.retrieval.query_planner import plan_sports_queries
from app.retrieval.evidence import EvidencePack
from app.retrieval.quality_gate import check_retrieval_quality


@pytest.fixture()
def isolated_db(monkeypatch):
    tmp = tempfile.mkdtemp(prefix="xyle_srcval_")
    monkeypatch.setenv("XYLE_DATA_DIR", tmp)
    monkeypatch.setenv("XYLE_WEB_SEARCH_ENABLED", "true")
    from app.config import settings
    from app.db import models

    settings.data_dir = __import__("pathlib").Path(tmp)
    settings.database_url = f"sqlite:///{tmp}/xyle.db"
    models.rebind_engine(settings.database_url)
    models.init_db()
    yield


# --- PART 4: source validation -------------------------------------------

def test_validate_rejects_example_org():
    r = validate_source({"url": "https://example.org/web/x", "cleanedText": "content " * 50})
    assert r.valid is False
    assert r.isMock is True


def test_validate_rejects_mock_provider():
    r = validate_source({"url": "https://espn.com/x", "provider": "mock", "cleanedText": "real text " * 50})
    assert r.valid is False and r.isMock is True


def test_validate_rejects_non_http():
    r = validate_source({"url": "ftp://x.com/a", "cleanedText": "x" * 300})
    assert r.valid is False and r.isMock is False


def test_validate_rejects_empty_content():
    r = validate_source({"url": "https://espn.com/x", "cleanedText": "   ", "fetchStatus": "success"})
    assert r.valid is False


def test_validate_rejects_failed_fetch():
    r = validate_source({"url": "https://espn.com/x", "fetchStatus": "error", "cleanedText": "data " * 60})
    assert r.valid is False


def test_validate_rejects_query_echo():
    r = validate_source({"url": "https://espn.com/x", "title": "who is playing today", "query": "who is playing today?"})
    assert r.valid is False


def test_validate_accepts_real_source():
    r = validate_source({"url": "https://www.espn.com/soccer/", "title": "Fixtures", "cleanedText": "Today's matches: A vs B. " * 30, "fetchStatus": "success", "provider": "brave"})
    assert r.valid is True and r.isMock is False


# --- PART 1: mock gating --------------------------------------------------

def test_mock_not_allowed_in_production(monkeypatch):
    monkeypatch.setenv("XYLE_APP_ENV", "production")
    monkeypatch.delenv("ALLOW_MOCK_SEARCH", raising=False)
    assert is_dev_environment() is False
    assert mock_search_allowed() is False


def test_mock_allowed_in_dev_with_flag(monkeypatch):
    monkeypatch.setenv("XYLE_APP_ENV", "development")
    monkeypatch.setenv("ALLOW_MOCK_SEARCH", "true")
    assert is_dev_environment() is True
    assert mock_search_allowed() is True


# --- PART 7: sports task routing -----------------------------------------

def test_classify_sports_schedule():
    assert classify_task("who is playing in the world cup today?") == "sports_schedule"
    assert classify_task("what are the nba scores") == "sports_schedule"
    assert classify_task("explain quantum computing") == "general"


def test_sports_decision_forces_fresh_search():
    d = plan_retrieval("who is playing in the world cup today?")
    assert d.taskType == "sports_schedule"
    assert d.freshnessRequired == "high"
    assert d.shouldUseWebSearch is True


def test_sports_queries_not_raw_message():
    qs = plan_sports_queries("who is playing in the world cup today?")
    assert qs
    assert all(q != "who is playing in the world cup today?" for q in qs)
    assert any("World Cup" in q for q in qs)


# --- PART 1+3: mock provider active, no leakage ---------------------------

@pytest.mark.asyncio
async def test_coordinator_mock_active_no_leakage(isolated_db, monkeypatch):
    monkeypatch.setenv("XYLE_APP_ENV", "production")
    monkeypatch.delenv("ALLOW_MOCK_SEARCH", raising=False)
    from app.config import settings
    settings.web_search_provider = "mock"

    from app.retrieval.coordinator import RetrievalCoordinator

    coord = RetrievalCoordinator(rag=None)
    result = await coord.run(user_message="who is playing in the world cup today?", web_search_mode="auto")

    assert result.mock_active is True
    assert result.search_unavailable is True
    assert result.valid_sources == []
    ev = result.evidence.to_dict()
    assert all("example.org" not in (u.get("url") or "") for u in ev["urlsOpened"])
    assert any("not available" in e or "UNAVAILABLE" in e.upper() for e in result.system_extensions)


# --- PART 2 / acceptance test 2: web search unavailable -------------------

@pytest.mark.asyncio
async def test_coordinator_web_disabled_unavailable(isolated_db, monkeypatch):
    from app.config import settings
    settings.web_search_enabled = False
    try:
        from app.retrieval.coordinator import RetrievalCoordinator

        coord = RetrievalCoordinator(rag=None)
        result = await coord.run(user_message="latest news today", web_search_mode="auto")
        assert result.search_unavailable is True
        assert result.valid_sources == []
    finally:
        settings.web_search_enabled = True


# --- acceptance test 3: real provider returns valid sources ---------------

@pytest.mark.asyncio
async def test_coordinator_real_provider_surfaces_valid(isolated_db, monkeypatch):
    from app.config import settings
    settings.web_search_provider = "brave"

    from app.web_search.schema import SearchResult
    import app.web_search.providers as providers_mod
    from app.web_search import fetcher as fetcher_mod

    class FakeProvider:
        name = "brave"

        async def search(self, query, max_results=8):
            return [
                SearchResult(id="S1", title="World Cup Fixtures", url="https://www.espn.com/soccer/fixtures", snippet="today", sourceName="ESPN"),
                SearchResult(id="S2", title="FIFA Schedule", url="https://www.fifa.com/schedule", snippet="today", sourceName="FIFA"),
            ]

    async def fake_read(self, result):
        return {
            "id": result.id, "url": result.url, "title": result.title,
            "snippet": result.snippet, "sourceName": result.sourceName,
            "cleanedText": "Today's World Cup matches: Team A vs Team B at 3pm. " * 20,
            "excerpt": "matches", "metadata": {"accessed_at": "now"}, "error": None,
        }

    monkeypatch.setattr(providers_mod, "get_web_search_provider", lambda name=None: FakeProvider())
    monkeypatch.setattr(fetcher_mod.WebFetcher, "read_search_result", fake_read)

    from app.retrieval.coordinator import RetrievalCoordinator

    coord = RetrievalCoordinator(rag=None)
    result = await coord.run(user_message="who is playing in the world cup today?", web_search_mode="auto")

    assert result.search_unavailable is False
    assert result.mock_active is False
    assert len(result.valid_sources) >= 1
    domains = {s["domain"] for s in result.valid_sources}
    assert any(d.endswith("espn.com") or d.endswith("fifa.com") for d in domains)
    assert all("example.org" not in s["url"] for s in result.valid_sources)


# --- PART 10: quality gate ------------------------------------------------

def test_gate_flags_mock_in_evidence():
    d = plan_retrieval("latest ai news")
    ev = EvidencePack()
    ev.add_url("https://news.example.org/x", "opened", title="x")
    res = check_retrieval_quality(answer="Here is the news.", decision=d, evidence=ev)
    assert res.passed is False


def test_gate_flags_unavailable_without_warning():
    d = plan_retrieval("who is playing in the world cup today?")
    ev = EvidencePack()
    res = check_retrieval_quality(
        answer="Currently, the latest matches are A vs B.",
        decision=d, evidence=ev,
        mock_active=True, search_unavailable=True, valid_source_count=0,
    )
    assert res.passed is False


def test_gate_passes_with_honest_caveat():
    d = plan_retrieval("who is playing in the world cup today?")
    ev = EvidencePack()
    res = check_retrieval_quality(
        answer="I couldn't access live web search, so this may be outdated. From my training knowledge...",
        decision=d, evidence=ev,
        mock_active=True, search_unavailable=True, valid_source_count=0,
    )
    assert res.passed is True
