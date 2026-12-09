"""Voice route tests.

Groq is mocked at the HTTP transport. respx patches the ``httpx`` package, while
this API calls Groq with ``httpx2`` (the client Starlette's TestClient requires).
``httpx2.MockTransport`` is the matching stand-in.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator

import httpx2
import pytest
from fastapi.testclient import TestClient

from app.auth import AuthUser, current_user
from app.main import app

GROQ_TRANSCRIBE = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_CHAT = "https://api.groq.com/openai/v1/chat/completions"


def _user() -> AuthUser:
    return AuthUser(id="11111111-1111-1111-1111-111111111111", email="a@example.com")


@pytest.fixture
def signed_in(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.delenv("GROQ_BASE_URL", raising=False)
    monkeypatch.delenv("CHAT_BASE_URL", raising=False)
    monkeypatch.delenv("CHAT_MODEL", raising=False)
    app.dependency_overrides[current_user] = _user
    yield
    app.dependency_overrides.clear()


def _install(
    monkeypatch: pytest.MonkeyPatch,
    handler: Callable[[httpx2.Request], httpx2.Response],
) -> None:
    transport = httpx2.MockTransport(handler)
    real = httpx2.AsyncClient

    def factory(
        *args: object,
        timeout: httpx2.Timeout | float | None = None,
        **kwargs: object,
    ) -> httpx2.AsyncClient:
        del args, kwargs
        return real(timeout=timeout, transport=transport)

    monkeypatch.setattr("app.voice.httpx2.AsyncClient", factory)


def _wav() -> bytes:
    return (
        b"RIFF$\x00\x00\x00WAVEfmt "
        b"\x10\x00\x00\x00\x01\x00\x01\x00\x80\xbb\x00\x00\x00\x77\x01\x00"
        b"\x02\x00\x10\x00data\x00\x00\x00\x00"
    )


def test_transcribe_rejects_missing_token() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/voice/transcribe",
            files={"file": ("hello.wav", b"abc", "audio/wav")},
        )
    assert response.status_code == 401


def test_transcribe_rejects_invalid_token() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/voice/transcribe",
            headers={"Authorization": "Bearer not-a-jwt"},
            files={"file": ("hello.wav", b"abc", "audio/wav")},
        )
    assert response.status_code == 401


def test_chat_rejects_missing_token() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/chat",
            json={"messages": [{"role": "user", "content": "Hello"}]},
        )
    assert response.status_code == 401


def test_chat_rejects_invalid_token() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/chat",
            headers={"Authorization": "Bearer not-a-jwt"},
            json={"messages": [{"role": "user", "content": "Hello"}]},
        )
    assert response.status_code == 401


def test_speak_rejects_missing_token() -> None:
    with TestClient(app) as client:
        response = client.post("/voice/speak", json={"text": "Hello"})
    assert response.status_code == 401


def test_speak_rejects_invalid_token() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/voice/speak",
            headers={"Authorization": "Bearer not-a-jwt"},
            json={"text": "Hello"},
        )
    assert response.status_code == 401


def test_transcribe_sends_audio_to_groq(
    signed_in: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    del signed_in
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json={"text": "What can you help me with today?"})

    _install(monkeypatch, handler)
    with TestClient(app) as client:
        response = client.post(
            "/voice/transcribe",
            headers={"Authorization": "Bearer user-token"},
            files={"file": ("hello.wav", b"RIFFaudio", "audio/wav")},
        )

    assert response.status_code == 200
    assert response.json() == {"text": "What can you help me with today?"}
    assert len(seen) == 1
    request = seen[0]
    assert str(request.url) == GROQ_TRANSCRIBE
    assert request.headers["authorization"] == "Bearer test-key"
    body = request.content
    assert b"whisper-large-v3-turbo" in body
    assert b"RIFFaudio" in body
    assert b"hello.wav" in body


def test_transcribe_rejects_empty_audio(signed_in: None) -> None:
    del signed_in
    with TestClient(app) as client:
        response = client.post(
            "/voice/transcribe",
            headers={"Authorization": "Bearer user-token"},
            files={"file": ("hello.wav", b"", "audio/wav")},
        )
    assert response.status_code == 400


def test_transcribe_reports_upstream_failure(
    signed_in: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    del signed_in

    def handler(request: httpx2.Request) -> httpx2.Response:
        del request
        return httpx2.Response(401, json={"error": "bad key"})

    _install(monkeypatch, handler)
    with TestClient(app) as client:
        response = client.post(
            "/voice/transcribe",
            headers={"Authorization": "Bearer user-token"},
            files={"file": ("hello.wav", b"RIFFaudio", "audio/wav")},
        )
    assert response.status_code == 502
    assert response.json()["detail"] == "The speech service returned HTTP 401"


def test_transcribe_requires_api_key(
    signed_in: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    del signed_in
    monkeypatch.delenv("GROQ_API_KEY")
    with TestClient(app) as client:
        response = client.post(
            "/voice/transcribe",
            headers={"Authorization": "Bearer user-token"},
            files={"file": ("hello.wav", b"RIFFaudio", "audio/wav")},
        )
    assert response.status_code == 500
    assert response.json()["detail"] == "GROQ_API_KEY is not set"


def test_chat_streams_groq_deltas(
    signed_in: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    del signed_in
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        body = (
            'data: {"choices":[{"delta":{"content":"Hello"}}]}\n\n'
            'data: {"choices":[{"delta":{"content":" there"}}]}\n\n'
            "data: [DONE]\n\n"
        )
        return httpx2.Response(200, text=body)

    _install(monkeypatch, handler)
    messages = [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi"},
        {"role": "user", "content": "What can you help me with today?"},
    ]
    with TestClient(app) as client:
        response = client.post(
            "/chat",
            headers={"Authorization": "Bearer user-token"},
            json={"messages": messages},
        )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    text = response.text
    assert 'data: {"delta": "Hello"}' in text
    assert 'data: {"delta": " there"}' in text
    assert text.strip().endswith("data: [DONE]")
    payload = json.loads(seen[0].content)
    assert payload["model"] == "openai/gpt-oss-120b"
    assert payload["stream"] is True
    assert payload["messages"][0] == {
        "role": "system",
        "content": (
            "You are Assistant. Today you can only hold a voice or text conversation. "
            "Calendar, email, memory, and search are coming and are not available yet. "
            "Say so if you are asked for them. "
            "Reply in one or two short spoken sentences, without markdown."
        ),
    }
    assert payload["messages"][1:] == messages
    assert seen[0].headers["authorization"] == "Bearer test-key"
    assert str(seen[0].url) == GROQ_CHAT


def test_chat_can_target_another_openai_server(
    signed_in: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    del signed_in
    monkeypatch.setenv("CHAT_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("CHAT_MODEL", "llama3.2")
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(
            200,
            text='data: {"choices":[{"delta":{"content":"Ok"}}]}\n\ndata: [DONE]\n\n',
        )

    _install(monkeypatch, handler)
    with TestClient(app) as client:
        response = client.post(
            "/chat",
            headers={"Authorization": "Bearer user-token"},
            json={"messages": [{"role": "user", "content": "Hello"}]},
        )

    assert response.status_code == 200
    assert str(seen[0].url) == "http://127.0.0.1:11434/v1/chat/completions"
    assert json.loads(seen[0].content)["model"] == "llama3.2"


def test_chat_requires_a_user_message(signed_in: None) -> None:
    del signed_in
    with TestClient(app) as client:
        response = client.post(
            "/chat",
            headers={"Authorization": "Bearer user-token"},
            json={"messages": [{"role": "assistant", "content": "Hi"}]},
        )
    assert response.status_code == 400


def test_chat_reports_upstream_failure(
    signed_in: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    del signed_in

    def handler(request: httpx2.Request) -> httpx2.Response:
        del request
        raise httpx2.ConnectError("offline")

    _install(monkeypatch, handler)
    with TestClient(app) as client:
        response = client.post(
            "/chat",
            headers={"Authorization": "Bearer user-token"},
            json={"messages": [{"role": "user", "content": "Hello"}]},
        )
    assert response.status_code == 502
    assert response.json()["detail"] == "The chat service is unreachable"


def test_speak_returns_wav(
    signed_in: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    del signed_in
    monkeypatch.delenv("GROQ_API_KEY")
    heard: list[str] = []

    def fake_synthesize(text: str) -> bytes:
        heard.append(text)
        return _wav()

    monkeypatch.setattr("app.voice.synthesize", fake_synthesize)
    with TestClient(app) as client:
        response = client.post(
            "/voice/speak",
            headers={"Authorization": "Bearer user-token"},
            json={"text": "  Hello there.  "},
        )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("audio/wav")
    assert response.content.startswith(b"RIFF")
    assert heard == ["Hello there."]


def test_speak_rejects_blank_text(signed_in: None) -> None:
    del signed_in
    with TestClient(app) as client:
        response = client.post(
            "/voice/speak",
            headers={"Authorization": "Bearer user-token"},
            json={"text": "   "},
        )
    assert response.status_code == 400
