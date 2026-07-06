from __future__ import annotations

from datetime import date, datetime, timezone

from app.news.dates import (
    brief_title,
    format_brief_date,
    format_brief_datetime,
    inject_published_header,
)


def test_format_brief_date():
    assert format_brief_date(date(2026, 6, 29)) == "June 29, 2026"


def test_format_brief_datetime():
    dt = datetime(2026, 6, 29, 19, 30, tzinfo=timezone.utc)
    label = format_brief_datetime(dt)
    assert label.startswith("Published June 29, 2026 at ")
    assert label.endswith("PT")


def test_brief_title():
    assert brief_title(date(2026, 6, 29)) == "Xyle Daily Brief — June 29, 2026"


def test_inject_published_header():
    md = "# Xyle Daily Brief — 2026-06-29\n\n## Executive Summary\n"
    published = datetime(2026, 6, 29, 19, 30, tzinfo=timezone.utc)
    out = inject_published_header(
        md,
        title="Xyle Daily Brief — June 29, 2026",
        published_at=published,
        run_type="manual",
    )
    assert out.startswith("# Xyle Daily Brief — June 29, 2026\n\n_Published June 29, 2026 at ")
    assert "manual run_" in out
