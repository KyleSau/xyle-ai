from __future__ import annotations

from datetime import datetime, timezone

from app.news.dates import brief_title, format_brief_date, format_brief_datetime, inject_published_header
from app.news.extractor import markdown_to_html
from app.news.store import NewsStore, slugify


def publish_digest(
    *,
    job_id: str,
    run_type: str,
    markdown: str,
    metadata: dict,
    store: NewsStore | None = None,
):
    store = store or NewsStore()
    today = datetime.now(timezone.utc).date()
    published_at = datetime.now(timezone.utc)
    title = brief_title(today)
    markdown = inject_published_header(markdown, title=title, published_at=published_at, run_type=run_type)
    slug = slugify(f"xyle-brief-{today.isoformat()}-{run_type}")
    existing = store.get_digest_by_slug(slug)
    if existing:
        slug = f"{slug}-{job_id[:8]}"
    return store.save_digest(
        {
            "job_id": job_id,
            "title": title,
            "slug": slug,
            "run_type": run_type,
            "digest_date": today,
            "markdown": markdown,
            "html": markdown_to_html(markdown),
            "digest_metadata": {
                **metadata,
                "date_display": format_brief_date(today),
                "published_at_display": format_brief_datetime(published_at),
            },
            "status": "published",
            "published_at": published_at,
        }
    )
