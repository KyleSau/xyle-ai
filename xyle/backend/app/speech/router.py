from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.config import settings
from app.speech import stt, tts
from app.speech.audio_utils import cleanup_paths, ffmpeg_available, temp_audio_dir

router = APIRouter(prefix="/api/speech", tags=["speech"])


class SynthesizeRequest(BaseModel):
    text: str
    voice: str | None = None
    format: str = "wav"


@router.get("/health")
def speech_health():
    return {
        "stt": {
            "provider": settings.stt_provider,
            "model": settings.stt_model_size,
            "loaded": stt.is_stt_loaded(),
            "error": stt.stt_load_error(),
        },
        "tts": {
            "provider": settings.tts_provider,
            "voice": settings.tts_voice,
            "loaded": tts.is_tts_loaded(),
            "error": tts.tts_load_error(),
        },
        "ffmpeg_available": ffmpeg_available(),
    }


@router.post("/transcribe")
async def transcribe(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(400, "Missing audio file")
    content = await file.read()
    if not content:
        raise HTTPException(400, "Empty audio file")

    suffix = Path(file.filename).suffix or ".webm"
    with temp_audio_dir() as tmp:
        src = tmp / f"{uuid.uuid4().hex}{suffix}"
        src.write_bytes(content)
        try:
            result = stt.transcribe_file(src)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(503, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(500, f"Transcription failed: {exc}") from exc
        finally:
            cleanup_paths(src)

    return {
        "text": result.text,
        "language": result.language,
        "duration_seconds": result.duration_seconds,
    }


@router.post("/synthesize")
async def synthesize(req: SynthesizeRequest):
    if not req.text.strip():
        raise HTTPException(400, "Text is required")
    try:
        result = tts.synthesize_text(req.text, voice=req.voice, output_format=req.format)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, f"Synthesis failed: {exc}") from exc

    return Response(content=result.audio_bytes, media_type="audio/wav")
