from __future__ import annotations

from app.news.jobs import run_news_job
from app.news.store import NewsStore


def schedule_news_run(run_type: str = "daily") -> str:
    store = NewsStore()
    job = store.create_job(run_type=run_type)
    return job.id


async def execute_scheduled_news(run_type: str = "daily") -> str:
    job_id = schedule_news_run(run_type=run_type)
    await run_news_job(job_id, run_type=run_type)
    return job_id
