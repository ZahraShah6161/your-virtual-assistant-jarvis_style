"""Kokoro-82M int8 synthesis on CPU.

The first run downloads the ONNX weights into api/models (about 120 MB).
A one-word phrase then synthesizes in a few seconds. Weights are not committed.
"""

from __future__ import annotations

import io
import wave

from app.tts import synthesize


def test_kokoro_says_hello() -> None:
    wav = synthesize("Hello.")
    assert wav.startswith(b"RIFF")
    with wave.open(io.BytesIO(wav), "rb") as handle:
        assert handle.getnchannels() == 1
        assert handle.getsampwidth() == 2
        assert handle.getframerate() > 0
        assert handle.getnframes() > 1000
