"""Local Kokoro-82M speech synthesis.

Weights are downloaded on first use into ``api/models`` and are not committed.
``scripts/download_kokoro.py`` fetches the same files ahead of time.
"""

from __future__ import annotations

import io
import os
import shutil
import threading
import urllib.error
import urllib.request
import wave
from pathlib import Path

import numpy as np

MODEL_DIR = Path(__file__).resolve().parent.parent / "models"
MODEL_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
    "model-files-v1.0/kokoro-v1.0.int8.onnx"
)
VOICES_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
    "model-files-v1.0/voices-v1.0.bin"
)
VOICE = "af_heart"
MIN_BYTES = 1_000_000

_lock = threading.Lock()
_engine: object | None = None


def model_path() -> Path:
    override = os.getenv("KOKORO_MODEL", "").strip()
    if override:
        return Path(override)
    return MODEL_DIR / "kokoro-v1.0.int8.onnx"


def voices_path() -> Path:
    override = os.getenv("KOKORO_VOICES", "").strip()
    if override:
        return Path(override)
    return MODEL_DIR / "voices-v1.0.bin"


def _ready(path: Path) -> bool:
    return path.is_file() and path.stat().st_size >= MIN_BYTES


def _download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    temporary = dest.with_suffix(dest.suffix + ".part")
    last_error: Exception | None = None
    for _attempt in range(3):
        try:
            request = urllib.request.Request(
                url,
                headers={"User-Agent": "assistant-kokoro-setup"},
            )
            with (
                urllib.request.urlopen(request, timeout=120) as response,
                temporary.open("wb") as handle,
            ):
                shutil.copyfileobj(response, handle)
            if temporary.stat().st_size < MIN_BYTES:
                raise RuntimeError(f"Download was too small: {url}")
            temporary.replace(dest)
            return
        except (OSError, urllib.error.URLError, TimeoutError, RuntimeError) as exc:
            last_error = exc
            temporary.unlink(missing_ok=True)
    raise RuntimeError(f"Could not download {url}") from last_error


def ensure_models() -> tuple[Path, Path]:
    model = model_path()
    voices = voices_path()
    if not _ready(model):
        _download(MODEL_URL, model)
    if not _ready(voices):
        _download(VOICES_URL, voices)
    return model, voices


def _load() -> object:
    global _engine
    if _engine is None:
        from kokoro_onnx import Kokoro

        model, voices = ensure_models()
        _engine = Kokoro(str(model), str(voices))
    return _engine


def wav_bytes(samples: np.ndarray, sample_rate: int) -> bytes:
    flat = np.asarray(samples, dtype=np.float32).reshape(-1)
    if flat.size == 0:
        raise RuntimeError("Kokoro returned no audio")
    pcm = np.clip(flat, -1.0, 1.0)
    frames = (pcm * 32767.0).astype(np.int16)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(frames.tobytes())
    return buffer.getvalue()


def synthesize(text: str) -> bytes:
    spoken = " ".join(text.split())
    if spoken == "":
        raise RuntimeError("Nothing to speak")
    with _lock:
        engine = _load()
        created = engine.create(spoken, voice=VOICE, speed=1.0, lang="en-us")  # type: ignore[attr-defined]
        samples = np.asarray(created[0], dtype=np.float32)
        rate = int(created[1])
    if rate <= 0:
        raise RuntimeError("Kokoro returned a bad sample rate")
    return wav_bytes(samples, rate)
