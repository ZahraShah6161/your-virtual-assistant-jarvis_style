#!/usr/bin/env python3
"""One voice round trip against a running API and a real Groq key.

Start local Supabase, download Kokoro weights, and start the API with
GROQ_API_KEY exported in that process. Then, from the repo root, with the
same key exported:

    uv run --project api python scripts/e2e_voice.py

The script signs in a throwaway local user unless ACCESS_TOKEN is already set.
It uploads fixtures/what-can-you-help-me-with.wav and prints each stage.

Optional environment:

    API_URL       default http://127.0.0.1:8000
    ACCESS_TOKEN  skip creating a user and call the API with this token
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

import httpx2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from tests.stack import StackError, create_user, delete_user, load_stack  # noqa: E402

FIXTURE = ROOT / "fixtures" / "what-can-you-help-me-with.wav"


def _report(stage: str, started: float, result: str) -> None:
    elapsed = time.perf_counter() - started
    print(f"{stage}\t{elapsed:.2f}s\t{result}", flush=True)


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 1


def _deltas(lines: list[str]) -> str:
    text = ""
    for line in lines:
        trimmed = line.strip()
        if not trimmed.startswith("data:"):
            continue
        data = trimmed.removeprefix("data:").strip()
        if data == "[DONE]":
            break
        payload = json.loads(data)
        if isinstance(payload, dict):
            delta = payload.get("delta")
            if isinstance(delta, str):
                text += delta
    return text


def main() -> int:
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if key == "":
        return _fail(
            "GROQ_API_KEY is not set. Export a real key, start the API with it, "
            "and run this script in that environment."
        )
    if not FIXTURE.is_file():
        return _fail(f"Missing fixture {FIXTURE}")

    api_url = os.environ.get("API_URL", "http://127.0.0.1:8000").rstrip("/")
    access = os.environ.get("ACCESS_TOKEN", "").strip()
    created_id: str | None = None
    stack = None
    print(
        f"API {api_url}. The API process must have been started with GROQ_API_KEY.",
        flush=True,
    )

    try:
        if access == "":
            try:
                stack = load_stack()
            except StackError as exc:
                return _fail(str(exc))
            user = create_user(stack, "Voice E2E")
            created_id = user.id
            access = user.access_token
            print(f"signed in throwaway user {user.email}", flush=True)

        headers = {"Authorization": f"Bearer {access}"}
        with httpx2.Client(timeout=180.0) as client:
            health = client.get(f"{api_url}/health")
            if health.status_code != 200:
                return _fail(f"API health check failed: HTTP {health.status_code}")

            started = time.perf_counter()
            transcribed = client.post(
                f"{api_url}/voice/transcribe",
                headers=headers,
                files={
                    "file": (
                        FIXTURE.name,
                        FIXTURE.read_bytes(),
                        "audio/wav",
                    )
                },
            )
            if transcribed.status_code != 200:
                return _fail(
                    f"transcribe HTTP {transcribed.status_code}: {transcribed.text}"
                )
            body = transcribed.json()
            transcript = body.get("text") if isinstance(body, dict) else None
            if not isinstance(transcript, str) or transcript.strip() == "":
                return _fail(f"transcribe returned no text: {body}")
            _report("transcribe", started, transcript.strip())

            started = time.perf_counter()
            lines: list[str] = []
            with client.stream(
                "POST",
                f"{api_url}/chat",
                headers={**headers, "Accept": "text/event-stream"},
                json={"messages": [{"role": "user", "content": transcript.strip()}]},
            ) as chat:
                if chat.status_code != 200:
                    detail = chat.read().decode()
                    return _fail(f"chat HTTP {chat.status_code}: {detail}")
                for line in chat.iter_lines():
                    lines.append(line)
            reply = _deltas(lines).strip()
            if reply == "":
                return _fail("chat returned an empty reply")
            _report("chat", started, reply)

            started = time.perf_counter()
            spoken = client.post(
                f"{api_url}/voice/speak",
                headers=headers,
                json={"text": reply},
            )
            if spoken.status_code != 200:
                return _fail(f"speak HTTP {spoken.status_code}: {spoken.text}")
            audio = spoken.content
            if not audio.startswith(b"RIFF"):
                return _fail("speak did not return a WAV")
            out = Path(tempfile.gettempdir()) / "assistant-e2e-reply.wav"
            out.write_bytes(audio)
            _report("speak", started, f"{out} ({len(audio)} bytes)")
    except StackError as exc:
        return _fail(str(exc))
    finally:
        if stack is not None and created_id is not None:
            delete_user(stack, created_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
