"""Retrieval coordinator.

Turns a :class:`RetrievalDecision` into actual retrieval work — reading uploaded
files, opening URLs (cache-aware), running fresh web search, consulting cached
web RAG — while recording everything in an :class:`EvidencePack` and building the
system-prompt extensions that ground the model honestly.

All network/embedding work is best-effort: failures are recorded as evidence
(failed access / browser-agent-required) rather than raised, so the model can be
honest about what it could and could not access.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from app.config import settings
from app.retrieval.evidence import EvidencePack
from app.retrieval.prompts import (
    MOCK_SEARCH_DEV_WARNING,
    NO_FAKE_SOURCE_INSTRUCTION,
    WEB_SEARCH_UNAVAILABLE_INSTRUCTION,
)
from app.retrieval.router import RetrievalDecision, plan_retrieval
from app.web import cache as web_cache
from app.web.source_validation import mock_search_allowed, validate_source

logger = logging.getLogger("xyle.retrieval.coordinator")

Emit = Callable[[dict[str, Any]], Awaitable[None]]

_PROFILE_HINT = ("linkedin.com", "twitter.com", "x.com", "glassdoor.com", "crunchbase.com")


@dataclass
class RetrievalResult:
    decision: RetrievalDecision
    evidence: EvidencePack
    system_extensions: list[str] = field(default_factory=list)
    local_chunks: list[dict[str, Any]] = field(default_factory=list)
    used_router: bool = True
    provider: str = ""
    mock_active: bool = False
    search_unavailable: bool = False
    valid_sources: list[dict[str, Any]] = field(default_factory=list)
    pages_read: int = 0

    def to_meta(self) -> dict[str, Any]:
        return {
            "decision": self.decision.to_dict(),
            "evidence": self.evidence.to_dict(),
            "provider": self.provider,
            "mockActive": self.mock_active,
            "searchUnavailable": self.search_unavailable,
            "validSources": self.valid_sources,
            "validSourceCount": len(self.valid_sources),
            "pagesRead": self.pages_read,
        }


class RetrievalCoordinator:
    def __init__(self, rag: Any = None) -> None:
        self.rag = rag
        self._web_rag = None

    @property
    def web_rag(self):
        if self._web_rag is None:
            from app.retrieval.web_rag import WebRagIndex

            embedder = getattr(self.rag, "embedder", None) if self.rag else None
            self._web_rag = WebRagIndex(embedder=embedder)
        return self._web_rag

    async def run(
        self,
        *,
        user_message: str,
        conversation_context: str = "",
        uploaded_files: list[dict[str, Any]] | None = None,
        known_links: list[str] | None = None,
        web_search_mode: str = "auto",
        emit: Emit | None = None,
    ) -> RetrievalResult:
        decision = plan_retrieval(
            user_message,
            conversation_context=conversation_context,
            uploaded_files=uploaded_files,
            known_links=known_links,
        )
        # Honor explicit on/off from the UI toggle.
        if web_search_mode == "off":
            decision.shouldUseWebSearch = False
            decision.freshnessRequired = "none"
        elif web_search_mode == "on":
            decision.shouldUseWebSearch = True
            if not decision.searchQueries:
                from app.retrieval.query_planner import plan_queries

                decision.searchQueries = plan_queries(user_message)

        evidence = EvidencePack()
        extensions: list[str] = []
        local_chunks: list[dict[str, Any]] = []
        web_state: dict[str, Any] = {
            "provider": "",
            "mock_active": False,
            "dev_mock": False,
            "search_unavailable": False,
            "valid_sources": [],
            "pages_read": 0,
        }

        await self._safe_emit(emit, {"type": "retrieval", "phase": "decision", "decision": decision.to_dict()})

        # 1) Uploaded files / local RAG.
        if decision.shouldReadUploadedFiles or decision.shouldUseLocalRag:
            file_block, local_chunks = self._read_local(user_message, uploaded_files, evidence)
            if file_block:
                extensions.append(file_block)

        # 2) Web search (freshness ordering) + cached web RAG.
        web_blocks: list[str] = []
        fresh_first = decision.freshnessRequired == "high"

        async def do_search() -> None:
            block = await self._run_web_search(decision, user_message, evidence, web_state, emit)
            if block:
                web_blocks.append(block)

        def do_cache() -> None:
            block = self._use_cached_web_rag(decision, user_message, evidence, web_state)
            if block:
                web_blocks.append(block)

        if decision.shouldUseWebSearch and fresh_first:
            await do_search()
            if decision.shouldUseCachedWebRag:
                do_cache()
        else:
            if decision.shouldUseCachedWebRag:
                do_cache()
            if decision.shouldUseWebSearch:
                await do_search()

        # 3) Explicit URL opening.
        if decision.shouldOpenUrls and decision.urls:
            block = await self._open_urls(decision, user_message, evidence, web_state, emit)
            if block:
                web_blocks.append(block)
        elif decision.shouldOpenUrls and not decision.urls:
            evidence.add_failure("requested URL", "no URL was provided or found to open")

        extensions.extend(web_blocks)

        # Determine if real web search was needed but produced no real sources.
        if decision.shouldUseWebSearch and not web_state["valid_sources"]:
            web_state["search_unavailable"] = True

        # 4) Honesty instructions.
        if web_state["search_unavailable"]:
            extensions.append(WEB_SEARCH_UNAVAILABLE_INSTRUCTION)
        if web_state["dev_mock"]:
            extensions.append("[DEV ONLY] " + MOCK_SEARCH_DEV_WARNING)
        if not evidence.is_empty():
            extensions.append(evidence.to_prompt_block())
            extensions.append(NO_FAKE_SOURCE_INSTRUCTION)

        await self._safe_emit(
            emit,
            {
                "type": "retrieval",
                "phase": "evidence",
                "evidence": evidence.to_dict(),
                "provider": web_state["provider"],
                "mockActive": web_state["mock_active"],
                "searchUnavailable": web_state["search_unavailable"],
                "validSources": web_state["valid_sources"],
            },
        )

        return RetrievalResult(
            decision=decision,
            evidence=evidence,
            system_extensions=[e for e in extensions if e],
            local_chunks=local_chunks,
            provider=web_state["provider"],
            mock_active=web_state["mock_active"],
            search_unavailable=web_state["search_unavailable"],
            valid_sources=web_state["valid_sources"],
            pages_read=web_state["pages_read"],
        )

    # --- local files ------------------------------------------------------
    def _read_local(
        self,
        user_message: str,
        uploaded_files: list[dict[str, Any]] | None,
        evidence: EvidencePack,
    ) -> tuple[str, list[dict[str, Any]]]:
        chunks: list[dict[str, Any]] = []
        seen_files: dict[str, str] = {}

        try:
            if uploaded_files:
                for f in uploaded_files:
                    fid = f.get("id") or f.get("file_id") or ""
                    fname = f.get("filename") or fid or "uploaded file"
                    if self.rag and fid:
                        hits = self.rag.search_file(fid, user_message, top_k=6)
                        chunks.extend(hits)
                        evidence.add_file(fid, fname, "read" if hits else "read")
                    else:
                        evidence.add_file(fid, fname, "read")
                    seen_files[fid] = fname
            elif self.rag:
                hits = self.rag.search(user_message, top_k=6)
                chunks.extend(hits)
                for h in hits:
                    fid = h.get("file_id", "")
                    if fid and fid not in seen_files:
                        seen_files[fid] = h.get("filename", fid)
                        evidence.add_file(fid, h.get("filename", fid), "read")
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("local retrieval failed: %s", exc)
            evidence.add_failure("local files", str(exc))

        if not chunks:
            return "", chunks

        body = "\n\n".join(
            f"[{c.get('filename', 'file')} p{c.get('page_number', 0)}] {c.get('text', '')}"
            for c in chunks
            if c.get("text")
        )
        block = (
            "Uploaded file / local knowledge context (actually read from indexed files):\n"
            + body
        )
        return block, chunks

    # --- web search -------------------------------------------------------
    async def _run_web_search(
        self,
        decision: RetrievalDecision,
        user_message: str,
        evidence: EvidencePack,
        web_state: dict[str, Any],
        emit: Emit | None,
    ) -> str:
        if not settings.web_search_enabled:
            evidence.add_failure("web search", "web search disabled")
            web_state["search_unavailable"] = True
            return ""

        from app.web_search.fetcher import WebFetcher
        from app.web_search.providers import get_web_search_provider
        from app.web_search.schema import SearchResult

        provider = get_web_search_provider()
        web_state["provider"] = provider.name
        mock_active = provider.name in {"mock", "demo", "fake"}
        dev_mock = mock_active and mock_search_allowed()
        web_state["mock_active"] = mock_active
        web_state["dev_mock"] = dev_mock

        queries = decision.searchQueries or [user_message.strip()]
        await self._safe_emit(emit, {"type": "retrieval", "phase": "queries", "queries": queries})

        # Mock provider in normal mode: never fabricate real sources.
        if mock_active and not dev_mock:
            evidence.add_failure(
                "web search", "real web search is not configured (mock provider active)"
            )
            web_state["search_unavailable"] = True
            await self._safe_emit(
                emit,
                {"type": "retrieval", "phase": "sources", "sources": [], "searchUnavailable": True},
            )
            return ""

        fetcher = WebFetcher()
        merged: dict[str, SearchResult] = {}
        idx = 1
        for query in queries[:4]:
            cached = web_cache.get_cached_search(provider.name, query)
            try:
                if cached is not None:
                    batch_raw = cached
                else:
                    results = await provider.search(query, max_results=settings.web_max_results)
                    batch_raw = [r.model_dump() for r in results]
                    web_cache.put_cached_search(provider.name, query, batch_raw)
            except Exception as exc:
                evidence.add_search(query, provider.name, 0)
                evidence.add_failure(f"search:{query}", str(exc))
                continue

            evidence.add_search(query, provider.name, len(batch_raw))
            for item in batch_raw:
                url = item.get("url")
                if not url or url in merged:
                    continue
                merged[url] = SearchResult(
                    id=f"S{idx}",
                    title=item.get("title", ""),
                    url=url,
                    snippet=item.get("snippet", ""),
                    sourceName=item.get("sourceName"),
                    publishedAt=item.get("publishedAt"),
                )
                idx += 1

        results = list(merged.values())[: settings.web_max_results]
        blocks: list[str] = []
        surfaced_sources: list[dict[str, Any]] = []
        for result in results[: settings.web_max_pages_to_read]:
            page = await fetcher.read_search_result(result)
            surfaced, content = self._ingest_page(
                result.url, page, evidence, web_state,
                provider=provider.name, source_name=result.sourceName,
                title=page.get("title") or result.title, snippet=result.snippet,
                query=user_message, dev_mock=dev_mock,
            )
            if surfaced and content:
                blocks.append(f"[{result.id}] {page.get('title') or result.title} ({result.url})\n{content[:2000]}")
                surfaced_sources.append(
                    {"id": result.id, "url": result.url, "title": page.get("title") or result.title}
                )

        await self._safe_emit(
            emit,
            {"type": "retrieval", "phase": "sources", "sources": surfaced_sources},
        )

        if not blocks:
            return ""
        prefix = "[DEV MOCK — not real] " if dev_mock else ""
        return f"{prefix}Live web search results (actually fetched this turn):\n" + "\n\n".join(blocks)

    def _ingest_page(
        self,
        url: str,
        page: dict[str, Any],
        evidence: EvidencePack,
        web_state: dict[str, Any],
        *,
        provider: str,
        source_name: str | None = None,
        title: str = "",
        snippet: str = "",
        query: str = "",
        dev_mock: bool = False,
    ) -> tuple[bool, str]:
        """Validate, snapshot + embed a fetched page. Returns (surfaced, content)."""
        text = page.get("cleanedText") or ""
        meta = page.get("metadata") or {}
        check = validate_source(
            {
                "url": url,
                "title": title or page.get("title") or "",
                "snippet": snippet,
                "cleanedText": text,
                "fetchStatus": "success" if text else "error",
                "provider": provider,
                "sourceName": source_name,
                "query": query,
                "metadata": meta,
            }
        )

        if not check.valid:
            if check.isMock:
                evidence.add_rejected(url, check.reason or "mock source", is_mock=True)
                # In dev mock mode we still let the model see labeled mock content.
                if dev_mock and text:
                    return True, text
                return False, ""
            if not text:
                err = page.get("error") or meta.get("error") or check.reason or "no content"
                evidence.add_url(url, "failed", error=str(err))
                if any(h in url.lower() for h in _PROFILE_HINT):
                    evidence.add_browser(url, "required", "profile/JS page needs a browser agent")
            else:
                evidence.add_rejected(url, check.reason or "invalid source")
            return False, ""

        # Valid, real source.
        try:
            view = web_cache.upsert_snapshot(
                url=url, title=title or page.get("title") or "", cleaned_text=text,
                source_quality="fetched",
            )
            evidence.add_url(url, "opened", title=view.title, fetched_at=view.fetched_at)
            added, _reason = self.web_rag.index_snapshot(view, expires_at_iso=view.expires_at)
            if added:
                web_cache.mark_embedded(view.id)
            web_state["valid_sources"].append(
                {"url": url, "title": view.title, "domain": view.domain}
            )
            web_state["pages_read"] += 1
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("ingest_page failed for %s: %s", url, exc)
            evidence.add_url(url, "opened", title=title or page.get("title") or "")
            web_state["valid_sources"].append({"url": url, "title": title, "domain": ""})
            web_state["pages_read"] += 1
        return True, text

    # --- explicit URL opening --------------------------------------------
    async def _open_urls(
        self,
        decision: RetrievalDecision,
        user_message: str,
        evidence: EvidencePack,
        web_state: dict[str, Any],
        emit: Emit | None,
    ) -> str:
        from app.web_search.fetcher import WebFetcher

        fetcher = WebFetcher()
        blocks: list[str] = []
        for url in decision.urls[: settings.web_max_pages_to_read]:
            # Prefer a fresh cached snapshot.
            snap = web_cache.get_snapshot_by_url(url)
            if snap and not snap.is_stale and snap.cleaned_text:
                evidence.add_cached(
                    source_id=snap.id, url=snap.url, title=snap.title,
                    fetched_at=snap.fetched_at, freshness_class=snap.freshness_class,
                    is_stale=False,
                )
                web_state["valid_sources"].append(
                    {"url": snap.url, "title": snap.title, "domain": snap.domain}
                )
                blocks.append(f"[cached] {snap.title} ({snap.url})\n{snap.cleaned_text[:2000]}")
                continue
            page = await fetcher.read_url(url)
            page_dict = {
                "cleanedText": page.cleanedText,
                "title": page.title,
                "metadata": page.metadata,
                "error": page.metadata.get("error"),
            }
            surfaced, content = self._ingest_page(
                url, page_dict, evidence, web_state,
                provider="user", title=page.title, query=user_message,
            )
            if surfaced and content:
                blocks.append(f"[opened] {page.title} ({url})\n{content[:2000]}")

        await self._safe_emit(emit, {"type": "retrieval", "phase": "opened", "urls": decision.urls})
        if not blocks:
            return ""
        return "Opened URLs (content fetched this turn or from fresh cache):\n" + "\n\n".join(blocks)

    # --- cached web RAG ---------------------------------------------------
    def _use_cached_web_rag(
        self,
        decision: RetrievalDecision,
        user_message: str,
        evidence: EvidencePack,
        web_state: dict[str, Any],
    ) -> str:
        try:
            hits = self.web_rag.search(user_message, top_k=5, include_stale=True)
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("cached web rag search failed: %s", exc)
            return ""
        if not hits:
            return ""

        # If freshness is high, stale cache is informational only.
        usable = []
        for h in hits:
            if h.get("isStale") and decision.freshnessRequired == "high":
                continue
            # Never resurface mock/placeholder cached content as a real source.
            if validate_source({"url": h.get("url") or "", "provider": h.get("sourceQuality")}).isMock:
                evidence.add_rejected(h.get("url") or "", "mock cached source", is_mock=True)
                continue
            usable.append(h)
            evidence.add_cached(
                source_id=h.get("sourceId") or "",
                url=h.get("url") or "",
                title=h.get("title") or "",
                fetched_at=h.get("fetchedAt"),
                freshness_class=h.get("freshnessClass") or "current",
                is_stale=bool(h.get("isStale")),
            )
            if not h.get("isStale"):
                web_state["valid_sources"].append(
                    {"url": h.get("url") or "", "title": h.get("title") or "", "domain": h.get("domain") or ""}
                )
        if not usable:
            return ""
        body = "\n\n".join(
            f"[cached {('STALE' if h.get('isStale') else 'ok')}] {h.get('title')} ({h.get('url')})\n{(h.get('text') or '')[:1500]}"
            for h in usable
        )
        return "Cached web sources (previously fetched; note stale markers):\n" + body

    async def _safe_emit(self, emit: Emit | None, event: dict[str, Any]) -> None:
        if emit is None:
            return
        try:
            await emit(event)
        except Exception:  # pragma: no cover - defensive
            pass
