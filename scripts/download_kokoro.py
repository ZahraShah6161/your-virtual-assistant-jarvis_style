#!/usr/bin/env python3
"""Download Kokoro-82M int8 weights into api/models/.

The files are gitignored. ``POST /voice/speak`` downloads them on first use
when this script has not been run.

    uv run --project api python scripts/download_kokoro.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))

from app.tts import ensure_models  # noqa: E402


def main() -> None:
    model, voices = ensure_models()
    print(f"Model: {model} ({model.stat().st_size} bytes)")
    print(f"Voices: {voices} ({voices.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
