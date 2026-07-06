from __future__ import annotations

import io
from dataclasses import dataclass

from app.config import settings
from app.speech.audio_utils import normalize_text_for_speech, split_text_chunks

_SAMPLE_RATE = 24000

_tts_pipeline = None
_tts_loaded = False
_tts_load_error: str | None = None


@dataclass
class SynthesisResult:
    audio_bytes: bytes
    format: str
    voice: str


def is_tts_loaded() -> bool:
    return _tts_loaded and _tts_pipeline is not None


def tts_load_error() -> str | None:
    return _tts_load_error


def _load_pipeline():
    """Load the Kokoro ONNX synthesis pipeline.

    Uses ``kokoro-onnx`` (ONNX Runtime) rather than the ``kokoro`` PyPI package so
    that synthesis works on Python 3.13+, where the torch-based ``kokoro`` package
    cannot be installed. Same Kokoro-82M voices, just a different runtime.
    """
    global _tts_pipeline, _tts_loaded, _tts_load_error
    if _tts_pipeline is not None:
        return _tts_pipeline
    if settings.tts_provider not in ("kokoro", "kokoro-onnx"):
        raise RuntimeError(f"Unsupported TTS provider: {settings.tts_provider}")
    try:
        from kokoro_onnx import Kokoro
    except ImportError as exc:
        _tts_load_error = "kokoro-onnx not installed — pip install kokoro-onnx soundfile"
        raise RuntimeError(_tts_load_error) from exc

    model_path = settings.kokoro_model_path
    voices_path = settings.kokoro_voices_path
    if not model_path.exists() or not voices_path.exists():
        _tts_load_error = (
            f"Kokoro model files missing (expected {model_path} and {voices_path}). "
            "Download kokoro-v1.0.onnx and voices-v1.0.bin from "
            "https://github.com/thewh1teagle/kokoro-onnx/releases"
        )
        raise RuntimeError(_tts_load_error)

    try:
        _tts_pipeline = Kokoro(str(model_path), str(voices_path))
        _tts_loaded = True
        _tts_load_error = None
        return _tts_pipeline
    except Exception as exc:
        _tts_load_error = str(exc)
        raise RuntimeError(f"Failed to load Kokoro TTS: {exc}") from exc


def synthesize_text(text: str, *, voice: str | None = None, output_format: str = "wav") -> SynthesisResult:
    if not text.strip():
        raise ValueError("Text is required for synthesis")
    if output_format.lower() != "wav":
        raise ValueError("Only wav format is supported in MVP")

    import numpy as np
    import soundfile as sf

    spoken = normalize_text_for_speech(text, max_chars=settings.tts_max_chars)
    voice_id = voice or settings.tts_voice
    pipeline = _load_pipeline()

    parts = split_text_chunks(spoken, chunk_size=400)
    audio_parts: list[np.ndarray] = []
    for part in parts:
        samples, _ = pipeline.create(
            part,
            voice=voice_id,
            speed=settings.tts_speed,
            lang=settings.tts_lang,
        )
        if samples is not None and len(samples) > 0:
            audio_parts.append(np.asarray(samples, dtype=np.float32))

    if not audio_parts:
        raise RuntimeError("TTS produced no audio")

    merged = np.concatenate(audio_parts)
    buf = io.BytesIO()
    sf.write(buf, merged, _SAMPLE_RATE, format="WAV")

    return SynthesisResult(
        audio_bytes=buf.getvalue(),
        format="wav",
        voice=voice_id,
    )


def warmup() -> bool:
    """Eagerly load (and lightly exercise) the TTS model.

    Loading the Kokoro ONNX model is the slow part of the first read-aloud; doing
    it ahead of time on startup makes the first playback feel instant. Safe to
    call from a background thread — failures are swallowed so startup never breaks.
    """
    try:
        pipeline = _load_pipeline()
    except Exception:
        return False
    try:
        # One tiny synth warms the ONNX inference session/graph too.
        pipeline.create("Ready.", voice=settings.tts_voice, speed=settings.tts_speed, lang=settings.tts_lang)
    except Exception:
        pass
    return True


def reset_tts_cache_for_tests() -> None:
    global _tts_pipeline, _tts_loaded, _tts_load_error
    _tts_pipeline = None
    _tts_loaded = False
    _tts_load_error = None
