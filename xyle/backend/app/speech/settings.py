from __future__ import annotations

from app.config import settings


def speech_settings_dict() -> dict:
    return {
        "stt_provider": settings.stt_provider,
        "stt_model_size": settings.stt_model_size,
        "stt_device": settings.stt_device,
        "stt_compute_type": settings.stt_compute_type,
        "tts_provider": settings.tts_provider,
        "tts_voice": settings.tts_voice,
        "tts_max_chars": settings.tts_max_chars,
        "tts_speed": settings.tts_speed,
        "tts_lang": settings.tts_lang,
    }
