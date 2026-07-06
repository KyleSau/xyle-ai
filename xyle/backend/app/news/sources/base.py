from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass
class RawArticle:
    title: str
    url: str
    summary: str
    publisher: str
    category: str
    published_at: datetime | None
    source_name: str
    credibility_tier: int
    raw_text: str = ""
    image_url: str | None = None
