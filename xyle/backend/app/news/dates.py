from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

DISPLAY_TZ = ZoneInfo("America/Los_Angeles")
TZ_LABEL = "PT"


def format_brief_date(value: date) -> str:
    """June 29, 2026"""
    return f"{value.strftime('%B')} {value.day}, {value.year}"


def _localize(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(DISPLAY_TZ)


def format_brief_time(dt: datetime) -> str:
    """3:45 PM PT"""
    local = _localize(dt)
    hour = local.strftime("%I").lstrip("0") or "12"
    return f"{hour}:{local.strftime('%M %p')} {TZ_LABEL}"


def format_brief_datetime(dt: datetime, *, prefix: str = "Published") -> str:
    """Published June 29, 2026 at 3:45 PM PT"""
    local = _localize(dt)
    return f"{prefix} {format_brief_date(local.date())} at {format_brief_time(dt)}"


def brief_title(digest_date: date) -> str:
    return f"Xyle Daily Brief — {format_brief_date(digest_date)}"


def inject_published_header(markdown: str, *, title: str, published_at: datetime, run_type: str) -> str:
    """Ensure markdown opens with formatted title and published timestamp."""
    stamp = format_brief_datetime(published_at, prefix="Published")
    run_label = run_type.replace("_", " ")
    meta_line = f"_{stamp} · {run_label} run_"

    lines = markdown.splitlines()
    if not lines:
        return f"# {title}\n\n{meta_line}\n"

    if lines[0].startswith("# Xyle Daily Brief"):
        lines[0] = f"# {title}"
    else:
        lines.insert(0, f"# {title}")

    insert_at = 1
    if insert_at < len(lines) and lines[insert_at].strip() == "":
        insert_at += 1

    if insert_at < len(lines) and lines[insert_at].startswith("_Published"):
        lines[insert_at] = meta_line
    else:
        lines.insert(insert_at, meta_line)
        if insert_at + 1 >= len(lines) or lines[insert_at + 1].strip() != "":
            lines.insert(insert_at + 1, "")

    return "\n".join(lines)
