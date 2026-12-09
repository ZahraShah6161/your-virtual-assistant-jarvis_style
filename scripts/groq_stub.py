#!/usr/bin/env python3
"""Local stand-in for Groq's OpenAI-compatible HTTP API.

This is not a test of transcription or chat, and CI does not use it.
Unit tests mock httpx2 instead. Use this only to exercise the signed-in
workspace when you do not have a GROQ_API_KEY. Point the API at it:

    GROQ_API_KEY=stub-not-a-real-key
    GROQ_BASE_URL=http://127.0.0.1:8765/v1
    CHAT_BASE_URL=http://127.0.0.1:8765/v1

Transcription always returns a fixed sentence. Chat always streams a fixed
reply. The API still speaks that reply with real Kokoro.

    python scripts/groq_stub.py
"""

from __future__ import annotations

import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TRANSCRIPT = "What can you help me with today?"
REPLY = (
    "I can talk with you by voice or text. "
    "Calendar, email, memory, and search are coming."
)


class GroqStubHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:
        print(f"groq stub: {self.command} {self.path}", flush=True)

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return b""
        return self.rfile.read(length)

    def do_GET(self) -> None:
        body = (
            b"groq stub for UI checks without a Groq key.\n"
            b"POST /v1/audio/transcriptions and /v1/chat/completions.\n"
        )
        self._bytes(200, "text/plain; charset=utf-8", body)

    def do_POST(self) -> None:
        self._read_body()
        path = self.path.split("?", 1)[0]
        if path.endswith("/audio/transcriptions"):
            payload = json.dumps({"text": TRANSCRIPT}).encode()
            self._bytes(200, "application/json", payload)
            return
        if path.endswith("/chat/completions"):
            self._stream_reply()
            return
        self._bytes(404, "text/plain; charset=utf-8", b"groq stub: unknown path\n")

    def _bytes(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _stream_reply(self) -> None:
        delay = float(os.environ.get("STUB_WORD_DELAY", "0.08"))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        words = REPLY.split(" ")
        for index, word in enumerate(words):
            piece = word if index == 0 else f" {word}"
            payload = json.dumps({"choices": [{"delta": {"content": piece}}]})
            self.wfile.write(f"data: {payload}\n\n".encode())
            self.wfile.flush()
            if delay > 0:
                time.sleep(delay)
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()


def main() -> None:
    port = int(os.environ.get("STUB_PORT", "8765"))
    server = ThreadingHTTPServer(("127.0.0.1", port), GroqStubHandler)
    print(
        f"groq stub listening on http://127.0.0.1:{port}/v1 "
        "(fixed transcript and reply, not real Groq)",
        flush=True,
    )
    server.serve_forever()


if __name__ == "__main__":
    main()
