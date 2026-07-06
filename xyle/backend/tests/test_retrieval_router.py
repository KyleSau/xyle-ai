from __future__ import annotations

from app.retrieval.router import plan_retrieval
from app.retrieval.query_planner import extract_entities, plan_queries
from app.retrieval.evidence import EvidencePack
from app.retrieval.quality_gate import check_retrieval_quality
from app.web import cache as web_cache
from app.web.cache import SnapshotView
from app.retrieval import web_rag


# --- router ---------------------------------------------------------------

def test_current_info_triggers_web_search():
    d = plan_retrieval("What are the latest AI model releases this week?")
    assert d.shouldUseWebSearch is True
    assert d.freshnessRequired in {"medium", "high"}
    assert d.searchQueries


def test_no_search_when_user_forbids():
    d = plan_retrieval("From memory only, don't search the web: explain TCP.")
    assert d.shouldUseWebSearch is False
    assert d.freshnessRequired == "none"


def test_url_in_message_opens_url():
    d = plan_retrieval("Check this site https://example.com/post and summarize it")
    assert d.shouldOpenUrls is True
    assert any("example.com" in u for u in d.urls)


def test_file_reference_reads_uploaded():
    d = plan_retrieval("Is this resume good?")
    assert d.shouldReadUploadedFiles is True
    assert d.shouldUseLocalRag is True


def test_uploaded_file_present():
    d = plan_retrieval("Summarize", uploaded_files=[{"id": "f1", "filename": "a.pdf"}])
    assert d.shouldReadUploadedFiles is True


def test_linkedin_triggers_browser_agent_and_search():
    d = plan_retrieval(
        "would you say this resume is good in the current tech market? go to his LinkedIn",
        uploaded_files=[{"id": "f1", "filename": "resume.pdf", "text": "Kyle Saunders Yardi Senior AI Engineer"}],
    )
    assert d.shouldUseBrowserAgent is True
    assert d.shouldOpenUrls is True
    assert d.shouldUseWebSearch is True
    assert d.shouldReadUploadedFiles is True


def test_cached_trigger():
    d = plan_retrieval("What changed since my last search on Nvidia?")
    assert d.shouldUseCachedWebRag is True


# --- query planner --------------------------------------------------------

def test_extract_entities_name_and_url():
    e = extract_entities("Look at Kyle Saunders profile https://linkedin.com/in/kyle")
    assert "Kyle Saunders" in e.names
    assert any("linkedin" in u for u in e.urls)


def test_plan_queries_profile_and_market():
    e = extract_entities("Kyle Saunders Yardi Senior AI Engineer RAG MCP")
    qs = plan_queries("review resume", e, profile_intent=True)
    assert any("linkedin.com/in" in q for q in qs)
    assert any("Kyle Saunders" in q for q in qs)
    # never the raw full message
    assert "review resume" not in qs


def test_plan_queries_not_raw_message():
    qs = plan_queries("would you say this resume is good in the current tech market?")
    assert all(q.strip() != "would you say this resume is good in the current tech market?" for q in qs)


# --- cache helpers --------------------------------------------------------

def test_canonicalize_url_strips_tracking():
    a = web_cache.canonicalize_url("https://www.Example.com/post/?utm_source=x#frag")
    assert a == "https://example.com/post"


def test_classify_freshness():
    assert web_cache.classify_freshness("https://www.reuters.com/x") == "breaking"
    assert web_cache.classify_freshness("https://docs.python.org/3/") == "docs"
    assert web_cache.classify_freshness("https://en.wikipedia.org/wiki/X") == "evergreen"
    assert web_cache.classify_freshness("https://linkedin.com/in/x") == "current"


def test_content_hash_stable():
    assert web_cache.content_hash(" hello ") == web_cache.content_hash("hello")


# --- web rag filtering ----------------------------------------------------

def _view(text: str, *, url: str = "https://docs.python.org/3/", quality: str = "fetched") -> SnapshotView:
    return SnapshotView(
        id="s1", url=url, canonical_url=url, title="t", domain="docs.python.org",
        fetched_at="2026-01-01T00:00:00", published_at=None, cleaned_text=text,
        content_hash=web_cache.content_hash(text), source_type="web",
        source_quality=quality, freshness_class="docs", expires_at="", is_stale=False,
    )


def test_should_embed_rejects_mock():
    ok, reason = web_rag.should_embed(_view("real content " * 50, quality="mock"))
    assert ok is False


def test_should_embed_rejects_short():
    ok, _ = web_rag.should_embed(_view("too short"))
    assert ok is False


def test_should_embed_rejects_blocked():
    ok, _ = web_rag.should_embed(_view("Please enable JavaScript to continue. captcha"))
    assert ok is False


def test_should_embed_accepts_real_doc():
    ok, _ = web_rag.should_embed(_view("Real documentation content. " * 40))
    assert ok is True


# --- evidence + quality gate ---------------------------------------------

def test_quality_gate_flags_pretend_access():
    decision = plan_retrieval("go to his LinkedIn and review it https://linkedin.com/in/x")
    ev = EvidencePack()
    ev.add_failure("https://linkedin.com/in/x", "access failed")
    res = check_retrieval_quality(
        answer="I visited his LinkedIn and his profile shows 10 years experience.",
        decision=decision,
        evidence=ev,
    )
    assert res.passed is False
    assert any("link/profile" in p for p in res.problems)


def test_quality_gate_flags_mock_citation():
    decision = plan_retrieval("latest news on AI")
    ev = EvidencePack()
    ev.add_search("AI news 2026", "mock", 3)
    res = check_retrieval_quality(
        answer="According to example.org the news is...",
        decision=decision,
        evidence=ev,
    )
    assert res.passed is False


def test_quality_gate_passes_clean():
    decision = plan_retrieval("explain binary search from memory, don't search")
    ev = EvidencePack()
    res = check_retrieval_quality(answer="Binary search works by...", decision=decision, evidence=ev)
    assert res.passed is True


def test_quality_gate_flags_missing_search():
    decision = plan_retrieval("what is the latest version of Next.js?")
    ev = EvidencePack()  # nothing ran
    res = check_retrieval_quality(answer="The latest is X.", decision=decision, evidence=ev)
    assert res.passed is False


def test_evidence_pack_prompt_block():
    ev = EvidencePack()
    ev.add_file("f1", "resume.pdf")
    ev.add_search("query", "mock", 2)
    ev.add_url("https://x.com", "failed", error="403")
    block = ev.to_prompt_block()
    assert "READ uploaded file" in block
    assert "SEARCHED" in block
    assert "FAILED to access" in block
