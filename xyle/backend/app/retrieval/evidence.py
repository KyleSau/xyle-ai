"""Evidence pack: an auditable record of what retrieval actually happened.

The orchestrator fills this in as it reads files, opens URLs, runs searches and
reuses cached sources. It is attached to generation metadata (for the UI) and a
compact text form is injected into the prompt so the model can ground its answer
and honestly distinguish read / searched / cached / stale / failed / inferred.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class FileRead:
    id: str
    filename: str
    status: str = "read"  # read | failed


@dataclass
class UrlOpened:
    url: str
    status: str  # opened | failed | cached
    title: str = ""
    fetchedAt: str | None = None
    error: str | None = None


@dataclass
class WebSearchRun:
    query: str
    provider: str
    results_count: int = 0


@dataclass
class CachedSourceUsed:
    sourceId: str
    url: str
    title: str = ""
    fetchedAt: str | None = None
    freshnessClass: str = "current"
    isStale: bool = False


@dataclass
class BrowserAgentStatus:
    url: str
    status: str  # required | succeeded | failed | unavailable
    detail: str = ""


@dataclass
class FailedAccess:
    target: str
    reason: str


@dataclass
class RejectedSource:
    url: str
    reason: str
    isMock: bool = False


@dataclass
class EvidencePack:
    filesRead: list[FileRead] = field(default_factory=list)
    urlsOpened: list[UrlOpened] = field(default_factory=list)
    webSearchesRun: list[WebSearchRun] = field(default_factory=list)
    cachedSourcesUsed: list[CachedSourceUsed] = field(default_factory=list)
    browserAgentStatus: list[BrowserAgentStatus] = field(default_factory=list)
    failedAccessAttempts: list[FailedAccess] = field(default_factory=list)
    rejectedSources: list[RejectedSource] = field(default_factory=list)

    # --- mutation helpers ------------------------------------------------
    def add_file(self, file_id: str, filename: str, status: str = "read") -> None:
        self.filesRead.append(FileRead(id=file_id, filename=filename, status=status))

    def add_url(self, url: str, status: str, *, title: str = "", fetched_at: str | None = None, error: str | None = None) -> None:
        self.urlsOpened.append(UrlOpened(url=url, status=status, title=title, fetchedAt=fetched_at, error=error))

    def add_search(self, query: str, provider: str, results_count: int = 0) -> None:
        self.webSearchesRun.append(WebSearchRun(query=query, provider=provider, results_count=results_count))

    def add_cached(self, *, source_id: str, url: str, title: str = "", fetched_at: str | None = None, freshness_class: str = "current", is_stale: bool = False) -> None:
        self.cachedSourcesUsed.append(
            CachedSourceUsed(
                sourceId=source_id, url=url, title=title, fetchedAt=fetched_at,
                freshnessClass=freshness_class, isStale=is_stale,
            )
        )

    def add_browser(self, url: str, status: str, detail: str = "") -> None:
        self.browserAgentStatus.append(BrowserAgentStatus(url=url, status=status, detail=detail))

    def add_failure(self, target: str, reason: str) -> None:
        self.failedAccessAttempts.append(FailedAccess(target=target, reason=reason))

    def add_rejected(self, url: str, reason: str, *, is_mock: bool = False) -> None:
        self.rejectedSources.append(RejectedSource(url=url, reason=reason, isMock=is_mock))

    # --- queries ---------------------------------------------------------
    def is_empty(self) -> bool:
        return not any(
            [
                self.filesRead,
                self.urlsOpened,
                self.webSearchesRun,
                self.cachedSourcesUsed,
                self.browserAgentStatus,
                self.failedAccessAttempts,
            ]
        )

    def any_source_accessed(self) -> bool:
        """True if at least one tool actually returned content."""
        if any(f.status == "read" for f in self.filesRead):
            return True
        if any(u.status in {"opened", "cached"} for u in self.urlsOpened):
            return True
        if any(s.results_count > 0 for s in self.webSearchesRun):
            return True
        if self.cachedSourcesUsed:
            return True
        return False

    def to_dict(self) -> dict[str, Any]:
        return {
            "filesRead": [asdict(x) for x in self.filesRead],
            "urlsOpened": [asdict(x) for x in self.urlsOpened],
            "webSearchesRun": [asdict(x) for x in self.webSearchesRun],
            "cachedSourcesUsed": [asdict(x) for x in self.cachedSourcesUsed],
            "browserAgentStatus": [asdict(x) for x in self.browserAgentStatus],
            "failedAccessAttempts": [asdict(x) for x in self.failedAccessAttempts],
            "rejectedSources": [asdict(x) for x in self.rejectedSources],
        }

    def to_prompt_block(self) -> str:
        """Compact, model-facing summary of what was actually accessed."""
        if self.is_empty():
            return ""
        lines: list[str] = ["RETRIEVAL EVIDENCE (ground your answer in these facts only):"]

        for f in self.filesRead:
            verb = "READ" if f.status == "read" else "FAILED TO READ"
            lines.append(f"- {verb} uploaded file: {f.filename}")
        for u in self.urlsOpened:
            if u.status == "opened":
                lines.append(f"- OPENED url: {u.url} (fetched {u.fetchedAt or 'just now'})")
            elif u.status == "cached":
                lines.append(f"- CACHED url: {u.url} (cached snapshot from {u.fetchedAt or 'unknown'})")
            else:
                lines.append(f"- FAILED to access url: {u.url} ({u.error or 'access failed'})")
        for s in self.webSearchesRun:
            lines.append(f"- SEARCHED ({s.provider}): \"{s.query}\" → {s.results_count} results")
        for c in self.cachedSourcesUsed:
            tag = "STALE CACHED" if c.isStale else "CACHED"
            lines.append(f"- {tag} source [{c.sourceId}]: {c.url} (fetched {c.fetchedAt or 'unknown'})")
        for b in self.browserAgentStatus:
            lines.append(f"- BROWSER AGENT {b.status} for {b.url} {('— ' + b.detail) if b.detail else ''}".rstrip())
        for fa in self.failedAccessAttempts:
            lines.append(f"- ACCESS FAILED: {fa.target} ({fa.reason})")

        lines.append(
            "Distinguish clearly in your answer between what was actually read, "
            "searched, cached, stale, failed to access, or merely inferred. Do not "
            "claim to have read or verified anything not listed above."
        )
        return "\n".join(lines)
