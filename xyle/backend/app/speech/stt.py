from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.config import settings
from app.speech.audio_utils import ensure_wav, ffmpeg_available


_stt_model = None
_stt_loaded = False
_stt_load_error: str | None = None


@dataclass
class TranscriptionResult:
    text: str
    language: str
    duration_seconds: float | None


def is_stt_loaded() -> bool:
    return _stt_loaded and _stt_model is not None


def stt_load_error() -> str | None:
    return _stt_load_error


def _load_model():
    global _stt_model, _stt_loaded, _stt_load_error
    if _stt_model is not None:
        return _stt_model
    if settings.stt_provider != "faster-whisper":
        raise RuntimeError(f"Unsupported STT provider: {settings.stt_provider}")
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        _stt_load_error = "faster-whisper not installed — pip install faster-whisper"
        raise RuntimeError(_stt_load_error) from exc

    device = settings.stt_device
    if device == "auto":
        device = "cuda"
        try:
            import torch

            if not torch.cuda.is_available():
                device = "cpu"
        except ImportError:
            device = "cpu"

    compute_type = settings.stt_compute_type
    if compute_type == "auto":
        compute_type = "float16" if device == "cuda" else "int8"

    try:
        _stt_model = WhisperModel(settings.stt_model_size, device=device, compute_type=compute_type)
        _stt_loaded = True
        _stt_load_error = None
        return _stt_model
    except Exception as exc:
        _stt_load_error = str(exc)
        raise RuntimeError(f"Failed to load Whisper model: {exc}") from exc


def _transcribe_path(model, path: Path):
    segments, info = model.transcribe(str(path), beam_size=5, vad_filter=True)
    text_parts = [seg.text.strip() for seg in segments if seg.text.strip()]
    return text_parts, info


def transcribe_file(audio_path: Path) -> TranscriptionResult:
    if audio_path.stat().st_size == 0:
        raise ValueError("Empty audio file")

    model = _load_model()

    # faster-whisper decodes audio internally via PyAV (bundled ffmpeg libraries),
    # so webm/ogg/mp4/wav all work without a system ffmpeg binary. Only fall back to
    # an ffmpeg conversion if direct decoding fails and ffmpeg happens to be available.
    try:
        text_parts, info = _transcribe_path(model, audio_path)
    except (ValueError, RuntimeError):
        raise
    except Exception as exc:
        if audio_path.suffix.lower() != ".wav" and ffmpeg_available():
            wav_path, is_temp = ensure_wav(audio_path)
            try:
                text_parts, info = _transcribe_path(model, wav_path)
            finally:
                if is_temp:
                    wav_path.unlink(missing_ok=True)
        else:
            raise RuntimeError(f"Could not decode audio: {exc}") from exc

    text = " ".join(text_parts).strip()
    if not text:
        raise ValueError("No speech detected in audio")
    return TranscriptionResult(
        text=text,
        language=getattr(info, "language", "en") or "en",
        duration_seconds=getattr(info, "duration", None),
    )


def warmup() -> bool:
    """Eagerly load the Whisper model so the first transcription isn't slow.

    Safe to call from a background thread; failures are swallowed.
    """
    try:
        _load_model()
        return True
    except Exception:
        return False


def reset_stt_cache_for_tests() -> None:
    global _stt_model, _stt_loaded, _stt_load_error
    _stt_model = None
    _stt_loaded = False
    _stt_load_error = None
