from __future__ import annotations

import re
from html import unescape
from urllib.parse import urlparse

try:
    from bs4 import BeautifulSoup
except ImportError:  # pragma: no cover
    BeautifulSoup = None  # type: ignore


def extract_readable_text(html: str, url: str = "") -> str:
    if not html.strip():
        return ""
    try:
        import trafilatura

        extracted = trafilatura.extract(html, url=url, include_comments=False, include_tables=True)
        if extracted and len(extracted.strip()) > 120:
            return _normalize(extracted)
    except Exception:
        pass
    if BeautifulSoup is not None:
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "aside"]):
            tag.decompose()
        return _normalize(soup.get_text("\n", strip=True))
    text = re.sub(r"<[^>]+>", " ", html)
    return _normalize(unescape(text))


def _normalize(text: str) -> str:
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def make_excerpt(text: str, limit: int = 480) -> str:
    cleaned = text.strip().replace("\n", " ")
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "…"


def domain_from_url(url: str) -> str:
    try:
        return urlparse(url).netloc or url
    except Exception:
        return url
