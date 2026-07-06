from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger("xyle.video.transcripts")


async def fetch_transcript(video_id: str) -> dict[str, Any]:
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except ImportError:
        return {
            "source": "unavailable",
            "text": None,
            "language": "en",
            "confidence_notes": "youtube-transcript-api not installed — pip install youtube-transcript-api",
            "segments_json": None,
        }

    try:
        segments = YouTubeTranscriptApi.get_transcript(video_id, languages=["en", "en-US", "en-GB"])
        text = " ".join(s["text"] for s in segments)
        return {
            "source": "youtube_caption",
            "text": text,
            "language": "en",
            "confidence_notes": "Auto-generated or uploaded captions from YouTube.",
            "segments_json": segments,
        }
    except Exception as exc:
        logger.info("Transcript unavailable for %s: %s", video_id, exc)
        return {
            "source": "metadata_only",
            "text": None,
            "language": "en",
            "confidence_notes": f"No transcript available ({exc}). Analysis uses title/description only.",
            "segments_json": None,
        }
