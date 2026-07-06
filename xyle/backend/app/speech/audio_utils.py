from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def convert_to_wav(input_path: Path, output_path: Path, *, sample_rate: int = 16000) -> None:
    if not ffmpeg_available():
        raise RuntimeError("ffmpeg not found — install ffmpeg and add it to PATH")
    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(input_path),
            "-ar",
            str(sample_rate),
            "-ac",
            "1",
            "-f",
            "wav",
            str(output_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "ffmpeg failed").strip()
        raise RuntimeError(f"ffmpeg conversion failed: {err[:500]}")


def ensure_wav(input_path: Path) -> tuple[Path, bool]:
    """Return wav path and whether a temp file was created (needs cleanup)."""
    if input_path.suffix.lower() == ".wav":
        return input_path, False
    if not ffmpeg_available():
        raise RuntimeError("Non-WAV audio requires ffmpeg")
    out = input_path.with_suffix(".converted.wav")
    convert_to_wav(input_path, out)
    return out, True


@contextmanager
def temp_audio_dir():
    path = Path(tempfile.mkdtemp(prefix="xyle-speech-"))
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def cleanup_paths(*paths: Path) -> None:
    for path in paths:
        try:
            if path.exists():
                path.unlink()
        except OSError:
            pass


def concatenate_wav_bytes(chunks: list[bytes]) -> bytes:
    if not chunks:
        return b""
    if len(chunks) == 1:
        return chunks[0]
    try:
        import io

        import numpy as np
        import soundfile as sf

        arrays = []
        rate = None
        for chunk in chunks:
            data, sr = sf.read(io.BytesIO(chunk))
            if rate is None:
                rate = sr
            elif sr != rate:
                raise RuntimeError("Sample rate mismatch in TTS chunks")
            arrays.append(data)
        merged = np.concatenate(arrays)
        buf = io.BytesIO()
        sf.write(buf, merged, rate, format="WAV")
        return buf.getvalue()
    except ImportError:
        # Fallback: return first chunk only
        return chunks[0]


def normalize_text_for_speech(text: str, *, max_chars: int = 8000) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"```[\s\S]*?```", " code block. ", cleaned)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"[#*_>~]", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_chars:
        cleaned = cleaned[: max_chars - 3].rstrip() + "..."
    return cleaned


def split_text_chunks(text: str, *, chunk_size: int = 400) -> list[str]:
    if len(text) <= chunk_size:
        return [text]
    parts: list[str] = []
    current = ""
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if not sentence:
            continue
        if len(current) + len(sentence) + 1 <= chunk_size:
            current = f"{current} {sentence}".strip()
        else:
            if current:
                parts.append(current)
            if len(sentence) <= chunk_size:
                current = sentence
            else:
                for i in range(0, len(sentence), chunk_size):
                    parts.append(sentence[i : i + chunk_size])
                current = ""
    if current:
        parts.append(current)
    return parts or [text[:chunk_size]]
