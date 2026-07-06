from __future__ import annotations

import io

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.speech import stt, tts
from app.speech.audio_utils import normalize_text_for_speech, split_text_chunks
from app.speech.router import router


@pytest.fixture
def speech_client():
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_speech_health(speech_client):
    res = speech_client.get("/api/speech/health")
    assert res.status_code == 200
    data = res.json()
    assert data["stt"]["provider"] == "faster-whisper"
    assert data["tts"]["provider"] == "kokoro-onnx"
    assert isinstance(data["stt"]["loaded"], bool)
    assert isinstance(data["tts"]["loaded"], bool)
    assert isinstance(data["ffmpeg_available"], bool)


def test_transcribe_rejects_missing_file(speech_client):
    res = speech_client.post("/api/speech/transcribe")
    assert res.status_code == 422


def test_transcribe_rejects_empty_file(speech_client):
    res = speech_client.post(
        "/api/speech/transcribe",
        files={"file": ("empty.webm", b"", "audio/webm")},
    )
    assert res.status_code == 400


def test_synthesize_rejects_empty_text(speech_client):
    res = speech_client.post("/api/speech/synthesize", json={"text": "   "})
    assert res.status_code == 400


def test_normalize_text_for_speech_strips_code_blocks():
    text = "Hello ```python\nprint(1)\n``` world"
    cleaned = normalize_text_for_speech(text)
    assert "print" not in cleaned
    assert "code block" in cleaned


def test_split_text_chunks():
    long = "A. " * 200
    chunks = split_text_chunks(long, chunk_size=100)
    assert len(chunks) > 1
    assert all(len(c) <= 100 for c in chunks)


def test_ensure_wav_passes_through_wav_without_ffmpeg(tmp_path, monkeypatch):
    from app.speech import audio_utils

    monkeypatch.setattr(audio_utils, "ffmpeg_available", lambda: False)
    wav = tmp_path / "sample.wav"
    wav.write_bytes(
        b"RIFF$\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00"
        b"@\x1f\x00\x00\x80>\x00\x00\x02\x00\x10\x00data\x00\x00\x00\x00"
    )
    out, is_temp = audio_utils.ensure_wav(wav)
    assert out == wav
    assert is_temp is False


def test_ensure_wav_requires_ffmpeg_for_webm(tmp_path, monkeypatch):
    from app.speech import audio_utils

    monkeypatch.setattr(audio_utils, "ffmpeg_available", lambda: False)
    webm = tmp_path / "sample.webm"
    webm.write_bytes(b"fake")
    with pytest.raises(RuntimeError, match="ffmpeg"):
        audio_utils.ensure_wav(webm)


def test_synthesize_returns_503_when_kokoro_unavailable(speech_client, monkeypatch):
    def fail_load():
        raise RuntimeError("kokoro not installed")

    monkeypatch.setattr(tts, "_load_pipeline", fail_load)
    res = speech_client.post("/api/speech/synthesize", json={"text": "Hello there"})
    assert res.status_code == 503
