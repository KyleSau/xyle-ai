"""Source validation.

A single, strict gate that decides whether a web "source" is real and useful
enough to be shown to the user, counted in "Found X sources", cited in answers,
or passed to the model as evidence.

Mock / placeholder / example.org sources and failed/empty fetches are rejected
here so they can never leak into the user-facing UI.
"""

from __future__ import annotations

import os
import re
from dataclasses import asdict, dataclass, field
from typing import Any
from urllib.parse import urlparse

from app.config import settings

# Domains that indicate placeholder / mock / demo content.
MOCK_DOMAIN_RE = re.compile(
    r"(^|\.)(example\.org|example\.com|example\.net|test\.example|localhost\.example)$",
    re.I,
)
MOCK_SUBSTRING_RE = re.compile(r"example\.org|example\.com|example\.net", re.I)
MOCK_PROVIDER_NAMES = {"mock", "demo", "fake", "placeholder"}
_TRUTHY = {"1", "true", "yes", "on"}


@dataclass
class SourceValidationResult:
    valid: bool
    isMock: bool
    reason: str | None = None
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def is_dev_environment() -> bool:
    env = (
        os.getenv("XYLE_APP_ENV")
        or os.getenv("NODE_ENV")
        or getattr(settings, "app_env", "")
        or ""
    ).lower()
    return env in {"dev", "development", "local"}


def mock_search_allowed() -> bool:
    """Mock search may only be *used as content* in development + opt-in."""
    if not is_dev_environment():
        return False
    env_flag = (os.getenv("ALLOW_MOCK_SEARCH") or "").lower() in _TRUTHY
    return env_flag or bool(getattr(settings, "allow_mock_search", False))


def _domain(url: str) -> str:
    try:
        netloc = urlparse(url).netloc.lower()
        return netloc[4:] if netloc.startswith("www.") else netloc
    except Exception:
        return ""


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower()).rstrip("?.!")


def looks_like_mock(
    *,
    url: str = "",
    provider: str | None = None,
    source_name: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> bool:
    metadata = metadata or {}
    if metadata.get("mock"):
        return True
    if (provider or "").lower() in MOCK_PROVIDER_NAMES:
        return True
    if (source_name or "").lower() in MOCK_PROVIDER_NAMES:
        return True
    if url and MOCK_SUBSTRING_RE.search(url):
        return True
    dom = _domain(url)
    if dom and MOCK_DOMAIN_RE.search(dom):
        return True
    return False


def is_query_echo(text: str, query: str) -> bool:
    """True if a title/snippet is just the user's query copied back."""
    if not text or not query:
        return False
    return _normalize(text) == _normalize(query)


def validate_source(source: dict[str, Any]) -> SourceValidationResult:
    """Validate a (possibly fetched) web source dict.

    Recognized keys: url, title, snippet, cleanedText, fetchStatus, provider,
    sourceName, query, metadata.
    """
    url = (source.get("url") or "").strip()
    title = source.get("title") or ""
    snippet = source.get("snippet") or ""
    cleaned_text = source.get("cleanedText")
    fetch_status = source.get("fetchStatus")
    provider = source.get("provider")
    source_name = source.get("sourceName")
    query = source.get("query") or ""
    metadata = source.get("metadata") or {}
    warnings: list[str] = []

    is_mock = looks_like_mock(url=url, provider=provider, source_name=source_name, metadata=metadata)
    if is_mock:
        return SourceValidationResult(valid=False, isMock=True, reason="mock/placeholder source")

    if not url:
        return SourceValidationResult(valid=False, isMock=False, reason="missing url")

    scheme = urlparse(url).scheme.lower()
    if scheme not in {"http", "https"}:
        return SourceValidationResult(valid=False, isMock=False, reason="url is not http/https")

    if not _domain(url):
        return SourceValidationResult(valid=False, isMock=False, reason="missing domain")

    if fetch_status is not None and str(fetch_status).lower() != "success":
        return SourceValidationResult(valid=False, isMock=False, reason=f"fetch status: {fetch_status}")

    if cleaned_text is not None and not str(cleaned_text).strip():
        return SourceValidationResult(valid=False, isMock=False, reason="empty page content")

    # Title/snippet that is just the query echoed back, with no real content.
    if not (cleaned_text and str(cleaned_text).strip()):
        if (is_query_echo(title, query) or is_query_echo(snippet, query)):
            return SourceValidationResult(valid=False, isMock=False, reason="source is just the query echoed back")

    if cleaned_text is not None and len(str(cleaned_text).strip()) < settings.web_rag_min_chars:
        warnings.append("short content")

    return SourceValidationResult(valid=True, isMock=False, warnings=warnings)
