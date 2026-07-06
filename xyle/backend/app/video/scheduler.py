from __future__ import annotations

from app.video.reports import analyze_youtube_video
from app.video.store import load_youtube_sources


async def run_scheduled_video_ingest() -> list[str]:
    job_ids = []
    for channel in load_youtube_sources():
        if not channel.get("enabled", True):
            continue
        # MVP: scheduled ingest requires channel RSS / API listing — placeholder hook
        _ = channel
    return job_ids
