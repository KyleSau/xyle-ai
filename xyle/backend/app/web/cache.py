"""Web cache: provider search results + fetched page snapshots.

Two independent caches:

* ``SearchResultCache`` — raw provider search results keyed by (provider, query).
* ``WebSourceSnapshot`` — fetched+extracted pages, with a freshness class and a
  TTL-derived ``expires_at`` used to decide staleness before reuse.

Freshness classes and default TTLs (configurable in ``settings``):

* ``breaking`` — news/breaking: ~1-6h
* ``current``  — market/company/person: ~1-14d
* ``docs``     — documentation/software: ~1-30d
* ``evergreen``— reference: ~30-180d
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse, urlunparse

from app.config import settings
from app.db import models
from app.db.models import SearchResultCache, WebSourceSnapshot

FreshnessClass = str  # "breaking" | "current" | "docs" | "evergreen"

_NEWS_DOMAINS = re.compile(
    r"(news|reuters|bloomberg|cnbc|theverge|techcrunch|arstechnica|bbc|nytimes|wsj|guardian)",
    re.I,
)
_DOCS_DOMAINS = re.compile(
    r"(docs\.|developer\.|/docs/|readthedocs|api\.|/reference|github\.com|npmjs\.com|pypi\.org)",
    re.I,
)
_PROFILE_DOMAINS = re.compile(
    r"(linkedin\.com|twitter\.com|x\.com|glassdoor\.com|crunchbase\.com)",
    re.I,
)
_REFERENCE_DOMAINS = re.compile(r"(wikipedia\.org|britannica\.com|\.edu/|stanford\.edu)", re.I)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def canonicalize_url(url: str) -> str:
    """Strip tracking params/fragments for stable dedupe keys."""
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return url.strip()
    scheme = parsed.scheme or "https"
    netloc = parsed.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = parsed.path.rstrip("/") or "/"
    # Drop query + fragment (most tracking noise lives there).
    return urlunparse((scheme, netloc, path, "", "", ""))


def domain_of(url: str) -> str:
    try:
        netloc = urlparse(url).netloc.lower()
        return netloc[4:] if netloc.startswith("www.") else netloc
    except Exception:
        return ""


def content_hash(text: str) -> str:
    return hashlib.sha256((text or "").strip().encode("utf-8", errors="ignore")).hexdigest()


def classify_freshness(url: str, *, hint: str | None = None) -> FreshnessClass:
    """Classify a source's freshness class from URL/domain and an optional hint."""
    if hint in {"breaking", "current", "docs", "evergreen"}:
        return hint
    dom = url or ""
    if _NEWS_DOMAINS.search(dom):
        return "breaking"
    if _DOCS_DOMAINS.search(dom):
        return "docs"
    if _REFERENCE_DOMAINS.search(dom):
        return "evergreen"
    if _PROFILE_DOMAINS.search(dom):
        return "current"
    return "current"


def ttl_for(freshness_class: FreshnessClass) -> int:
    return {
        "breaking": settings.web_ttl_breaking_seconds,
        "current": settings.web_ttl_current_seconds,
        "docs": settings.web_ttl_docs_seconds,
        "evergreen": settings.web_ttl_evergreen_seconds,
    }.get(freshness_class, settings.web_ttl_current_seconds)


# --- Search result cache ----------------------------------------------------


def _query_key(provider: str, query: str) -> str:
    norm = re.sub(r"\s+", " ", query.strip().lower())
    return hashlib.sha1(f"{provider}::{norm}".encode()).hexdigest()


def get_cached_search(provider: str, query: str) -> list[dict[str, Any]] | None:
    key = _query_key(provider, query)
    with models.SessionLocal() as db:
        row = (
            db.query(SearchResultCache)
            .filter(SearchResultCache.query_key == key, SearchResultCache.provider == provider)
            .order_by(SearchResultCache.created_at.desc())
            .first()
        )
        if row is None:
            return None
        if row.expires_at <= _now():
            return None
        return list(row.results_json or [])


def put_cached_search(provider: str, query: str, results: list[dict[str, Any]]) -> None:
    key = _query_key(provider, query)
    ttl = max(60, settings.search_cache_ttl_seconds)
    with models.SessionLocal() as db:
        db.add(
            SearchResultCache(
                query=query,
                query_key=key,
                provider=provider,
                results_json=results,
                expires_at=_now() + timedelta(seconds=ttl),
            )
        )
        db.commit()


# --- Web source snapshots ---------------------------------------------------


@dataclass
class SnapshotView:
    id: str
    url: str
    canonical_url: str
    title: str
    domain: str
    fetched_at: str
    published_at: str | None
    cleaned_text: str
    content_hash: str
    source_type: str
    source_quality: str
    freshness_class: str
    expires_at: str
    is_stale: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "sourceId": self.id,
            "url": self.url,
            "canonicalUrl": self.canonical_url,
            "title": self.title,
            "domain": self.domain,
            "fetchedAt": self.fetched_at,
            "publishedAt": self.published_at,
            "freshnessClass": self.freshness_class,
            "sourceQuality": self.source_quality,
            "contentHash": self.content_hash,
            "isStale": self.is_stale,
        }


def _view(row: WebSourceSnapshot) -> SnapshotView:
    return SnapshotView(
        id=row.id,
        url=row.url,
        canonical_url=row.canonical_url,
        title=row.title,
        domain=row.domain,
        fetched_at=row.fetched_at.isoformat() if row.fetched_at else "",
        published_at=row.published_at,
        cleaned_text=row.cleaned_text or "",
        content_hash=row.content_hash,
        source_type=row.source_type,
        source_quality=row.source_quality,
        freshness_class=row.freshness_class,
        expires_at=row.expires_at.isoformat() if row.expires_at else "",
        is_stale=bool(row.expires_at and row.expires_at <= _now()),
    )


def upsert_snapshot(
    *,
    url: str,
    title: str,
    cleaned_text: str,
    raw_text: str | None = None,
    published_at: str | None = None,
    source_type: str = "web",
    source_quality: str = "unknown",
    freshness_hint: str | None = None,
) -> SnapshotView:
    canonical = canonicalize_url(url)
    dom = domain_of(url)
    fclass = classify_freshness(url, hint=freshness_hint)
    chash = content_hash(cleaned_text)
    now = _now()
    expires = now + timedelta(seconds=ttl_for(fclass))

    with models.SessionLocal() as db:
        row = (
            db.query(WebSourceSnapshot)
            .filter(WebSourceSnapshot.canonical_url == canonical)
            .order_by(WebSourceSnapshot.created_at.desc())
            .first()
        )
        if row is None:
            row = WebSourceSnapshot(canonical_url=canonical)
            db.add(row)
        row.url = url
        row.title = title or row.title or dom
        row.domain = dom
        row.fetched_at = now
        row.published_at = published_at
        row.raw_text = raw_text
        row.cleaned_text = cleaned_text
        row.content_hash = chash
        row.source_type = source_type
        row.source_quality = source_quality
        row.freshness_class = fclass
        row.expires_at = expires
        # Content changed -> needs re-embedding.
        row.embedded = False
        db.commit()
        db.refresh(row)
        return _view(row)


def get_snapshot_by_url(url: str) -> SnapshotView | None:
    canonical = canonicalize_url(url)
    with models.SessionLocal() as db:
        row = (
            db.query(WebSourceSnapshot)
            .filter(WebSourceSnapshot.canonical_url == canonical)
            .order_by(WebSourceSnapshot.created_at.desc())
            .first()
        )
        return _view(row) if row else None


def mark_embedded(source_id: str) -> None:
    with models.SessionLocal() as db:
        row = db.get(WebSourceSnapshot, source_id)
        if row:
            row.embedded = True
            db.commit()


def is_stale(view: SnapshotView) -> bool:
    return view.is_stale
