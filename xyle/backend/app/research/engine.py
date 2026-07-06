from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from app.config import settings
from app.db.models import ResearchNoteRecord, ResearchSourceRecord
from app.providers.base import ModelProvider, get_provider
from app.research.citations import build_evidence_pack, build_sources_used, validate_citations
from app.research.fetcher import WebFetcher, fetch_mock_page
from app.research.gap_analyzer import analyze_gaps
from app.research.llm import get_research_provider
from app.research.note_extractor import extract_notes_from_source
from app.research.planner import create_research_plan
from app.research.report_writer import apply_verification_edits, verify_report, write_report
from app.research.schema import DEPTH_LIMITS, ResearchPlanData, SourcePreferences
from app.research.search import get_search_provider
from app.research.store import research_store

logger = logging.getLogger("xyle.research.engine")

_running_tasks: dict[str, asyncio.Task] = {}


class ResearchEngine:
    def __init__(
        self,
        provider: ModelProvider | None = None,
        search_provider=None,
        fetcher: WebFetcher | None = None,
    ) -> None:
        self.provider = provider or get_research_provider()
        self.search = search_provider or get_search_provider()
        self.fetcher = fetcher or WebFetcher()

    async def start_job(
        self,
        *,
        job_id: str,
        query: str,
        depth: str,
        source_config: dict,
        source_preferences: dict,
    ) -> None:
        task = asyncio.create_task(
            self._run_job(job_id, query, depth, source_config, source_preferences),
            name=f"research-{job_id}",
        )
        _running_tasks[job_id] = task
        task.add_done_callback(lambda _: _running_tasks.pop(job_id, None))

    async def _run_job(
        self,
        job_id: str,
        query: str,
        depth: str,
        source_config: dict,
        source_preferences: dict,
    ) -> None:
        started = time.perf_counter()
        limits = DEPTH_LIMITS.get(depth, DEPTH_LIMITS["standard"])
        stats: dict[str, Any] = {
            "rounds_completed": 0,
            "queries_run": 0,
            "sources_found": 0,
            "sources_read": 0,
            "notes_extracted": 0,
            "sources_cited": 0,
            "search_provider": self.search.name,
            "model_provider": self.provider.name,
            "errors_skipped": 0,
        }

        def emit(event_type: str, message: str, metadata: dict | None = None) -> None:
            research_store.add_event(job_id, event_type, message, metadata)

        def cancelled() -> bool:
            return research_store.is_cancelled(job_id)

        try:
            if cancelled():
                return

            research_store.update_job(job_id, status="planning")
            emit("plan_created", "Restating research objective and creating plan")
            prefs = SourcePreferences(**source_preferences)
            plan = await create_research_plan(
                self.provider,
                query,
                depth,
                prefs,
                model=settings.model,
            )
            research_store.save_plan(job_id, plan)
            emit(
                "plan_created",
                f"Created research plan with {len(plan.search_queries)} initial queries",
                {"objective": plan.objective, "subquestions": plan.subquestions},
            )

            seen_urls: set[str] = set()
            all_queries = list(plan.search_queries)
            notes: list[ResearchNoteRecord] = []
            sources: list[ResearchSourceRecord] = []

            for round_idx in range(limits["max_rounds"]):
                if cancelled():
                    return
                stats["rounds_completed"] = round_idx + 1
                round_queries = all_queries[: limits["max_queries_per_round"]]
                all_queries = all_queries[len(round_queries) :]

                research_store.update_job(job_id, status="searching")
                for q in round_queries:
                    if cancelled():
                        return
                    if research_store.count_sources(job_id) >= limits["max_sources_total"]:
                        break
                    stats["queries_run"] += 1
                    emit("search_started", f"Searching: {q}", {"query": q, "round": round_idx + 1})
                    try:
                        results = await self.search.search(q, max_results=limits["max_queries_per_round"])
                    except Exception as exc:
                        stats["errors_skipped"] += 1
                        emit("error", f"Search failed for '{q}': {exc}", {"query": q})
                        continue
                    emit("search_completed", f"Found {len(results)} results for '{q}'", {"query": q, "count": len(results)})
                    stats["sources_found"] += len(results)

                    for result in results:
                        if cancelled():
                            return
                        if research_store.count_sources(job_id) >= limits["max_sources_total"]:
                            break
                        if not result.url or result.url in seen_urls:
                            continue
                        seen_urls.add(result.url)

                        label_num = research_store.count_sources(job_id) + 1
                        source = research_store.add_source(
                            job_id=job_id,
                            label=f"S{label_num}",
                            url=result.url,
                            title=result.title,
                            publisher=result.source_name,
                            published_at=result.published_at,
                            source_type="web",
                        )
                        sources.append(source)
                        emit("source_opened", f"Opened source: {result.title}", {"url": result.url, "label": source.label})

                        research_store.update_job(job_id, status="reading")
                        if self.search.name == "mock" or "example.org" in result.url:
                            fetched = await fetch_mock_page(result)
                        elif source_config.get("web", True):
                            fetched = await self.fetcher.fetch(result)
                        else:
                            fetched = {"ok": False, "error": "web_disabled", "cleaned_text": result.snippet, "title": result.title, "url": result.url}

                        if not fetched.get("ok") and not fetched.get("cleaned_text"):
                            stats["errors_skipped"] += 1
                            research_store.update_source(source.id, fetch_error=fetched.get("error"))
                            continue

                        stats["sources_read"] += 1
                        research_store.update_source(
                            source.id,
                            raw_text=fetched.get("raw_text"),
                            cleaned_text=fetched.get("cleaned_text"),
                            publisher=fetched.get("publisher"),
                            accessed_at=fetched.get("accessed_at"),
                            title=fetched.get("title") or source.title,
                        )
                        emit(
                            "source_extracted",
                            f"Extracted content from {source.label}: {source.title[:80]}",
                            {"source_id": source.id, "label": source.label},
                        )

                        research_store.update_job(job_id, status="analyzing")
                        extracted = await extract_notes_from_source(
                            self.provider,
                            query=query,
                            title=source.title,
                            url=source.url,
                            cleaned_text=fetched.get("cleaned_text") or "",
                            model=settings.model,
                        )
                        for item in extracted:
                            note = research_store.add_note(
                                job_id=job_id,
                                source_id=source.id,
                                claim=item.claim,
                                summary=item.summary,
                                quote=item.quote,
                                confidence=item.confidence,
                                relevance_score=item.relevance_score,
                            )
                            notes.append(note)
                            stats["notes_extracted"] += 1
                            emit("note_created", f"Note: {item.claim[:120]}", {"source_id": source.id})

                if round_idx + 1 >= limits["max_rounds"]:
                    break
                if research_store.count_sources(job_id) >= limits["max_sources_total"]:
                    break

                notes_summary = "\n".join(f"- {n.claim}" for n in notes[:80])
                gap = await analyze_gaps(
                    self.provider,
                    query=query,
                    plan=plan,
                    notes_summary=notes_summary,
                    model=settings.model,
                )
                if gap.enough_evidence:
                    break
                if gap.contradictions:
                    emit("gap_identified", "Found potential contradictions; planning follow-up searches", {"items": gap.contradictions[:5]})
                if gap.unanswered_subquestions:
                    emit("gap_identified", "Identified unanswered subquestions", {"items": gap.unanswered_subquestions[:5]})
                new_queries = [q for q in gap.additional_search_queries if q.strip()]
                if not new_queries:
                    break
                all_queries.extend(new_queries)

            if cancelled():
                return

            sources = research_store.list_sources(job_id)
            notes = research_store.list_notes(job_id)
            if not sources:
                raise RuntimeError("No sources could be collected for this research job.")

            research_store.update_job(job_id, status="writing")
            emit("report_started", "Writing final research report")
            report_md = await write_report(
                self.provider,
                query=query,
                sources=sources,
                notes=notes,
                model=settings.model,
            )

            notes_by_source: dict[str, list[ResearchNoteRecord]] = {}
            for note in notes:
                notes_by_source.setdefault(note.source_id, []).append(note)
            evidence_pack, label_map = build_evidence_pack(sources, notes_by_source)
            invalid = validate_citations(report_md, set(label_map.keys()))
            if invalid:
                report_md += f"\n\n> Warning: invalid citation labels detected: {', '.join(invalid)}\n"

            research_store.update_job(job_id, status="verifying")
            emit("verification_started", "Verifying report against evidence")
            verification = await verify_report(
                self.provider,
                report=report_md,
                evidence_pack=evidence_pack,
                model=settings.model,
            )
            report_md = apply_verification_edits(report_md, verification)

            cited_labels = set()
            import re

            for label in re.findall(r"\[(S\d+)\]", report_md):
                cited_labels.add(label)
            stats["sources_cited"] = len(cited_labels)
            stats["elapsed_ms"] = int((time.perf_counter() - started) * 1000)

            sources_used = build_sources_used(sources)
            debug = {
                "stats": stats,
                "verification": verification.model_dump(),
                "invalid_citations": invalid,
                "depth": depth,
            }
            report = research_store.save_report(job_id, report_md, sources_used, debug)
            research_store.merge_stats(job_id, stats)
            research_store.update_job(job_id, status="complete")
            emit("report_completed", "Research report completed", {"report_id": report.id})
        except Exception as exc:
            logger.exception("Research job %s failed", job_id)
            research_store.update_job(job_id, status="failed", error_message=str(exc))
            research_store.add_event(job_id, "error", f"Research failed: {exc}")

    def cancel_job(self, job_id: str) -> bool:
        job = research_store.get_job(job_id)
        if not job or job.status in {"complete", "failed", "cancelled"}:
            return False
        research_store.update_job(job_id, status="cancelled")
        research_store.add_event(job_id, "error", "Research cancelled by user")
        task = _running_tasks.get(job_id)
        if task and not task.done():
            task.cancel()
        return True


research_engine = ResearchEngine()
