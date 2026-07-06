from __future__ import annotations

import re
from html import unescape

try:
    from bs4 import BeautifulSoup
except ImportError:  # pragma: no cover
    BeautifulSoup = None  # type: ignore


def extract_html_text(html: str, url: str = "") -> str:
    """Extract readable article text from HTML. Prefer readability when available."""
    if not html.strip():
        return ""

    try:
        import trafilatura

        extracted = trafilatura.extract(html, url=url, include_comments=False, include_tables=True)
        if extracted and len(extracted.strip()) > 200:
            return _normalize_text(extracted)
    except Exception:
        pass

    if BeautifulSoup is not None:
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "aside"]):
            tag.decompose()
        text = soup.get_text("\n", strip=True)
        return _normalize_text(text)

    text = re.sub(r"<[^>]+>", " ", html)
    return _normalize_text(unescape(text))


def _normalize_text(text: str) -> str:
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()
