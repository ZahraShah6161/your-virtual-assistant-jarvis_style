"""Speech-to-text, streaming chat, and local text-to-speech.

Transcription and chat talk to an OpenAI-compatible HTTP API. The defaults are
Groq. Set ``CHAT_BASE_URL`` and ``CHAT_MODEL`` to point chat at another server,
such as Ollama. Speech is synthesized on this machine with Kokoro.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from collections.abc import AsyncIterator
from typing import Literal, cast

import httpx2
from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.auth import current_user
from app.tts import synthesize

logger = logging.getLogger(__name__)

DEFAULT_GROQ_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_CHAT_MODEL = "openai/gpt-oss-120b"
TRANSCRIBE_MODEL = "whisper-large-v3-turbo"
MAX_AUDIO_BYTES = 25 * 1024 * 1024
SYSTEM_PROMPT = (
    "You are Assistant. Today you can only hold a voice or text conversation. "
    "Calendar, email, memory, and search are coming and are not available yet. "
    "Say so if you are asked for them. "
    "Reply in one or two short spoken sentences, without markdown."
)
_TIMEOUT = httpx2.Timeout(120.0)

router = APIRouter(dependencies=[Depends(current_user)])


class TranscribeResponse(BaseModel):
    text: str


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=40)


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


def _setting(name: str, default: str) -> str:
    value = os.getenv(name, "").strip()
    return value or default


def groq_api_key() -> str:
    key = os.getenv("GROQ_API_KEY", "").strip()
    if key == "":
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="GROQ_API_KEY is not set",
        )
    return key


def groq_base_url() -> str:
    return _setting("GROQ_BASE_URL", DEFAULT_GROQ_BASE_URL).rstrip("/")


def chat_base_url() -> str:
    override = os.getenv("CHAT_BASE_URL", "").strip()
    if override:
        return override.rstrip("/")
    return groq_base_url()


def chat_model() -> str:
    return _setting("CHAT_MODEL", DEFAULT_CHAT_MODEL)


def _media_type(upload: UploadFile) -> str:
    raw = upload.content_type or "application/octet-stream"
    media = raw.split(";", 1)[0].strip()
    return media or "application/octet-stream"


def _filename(upload: UploadFile) -> str:
    raw = (upload.filename or "").replace("\\", "/").split("/")[-1]
    if raw in {"", ".", ".."}:
        raw = ""
    if "." not in raw:
        extension = {
            "audio/wav": "wav",
            "audio/webm": "webm",
            "audio/mpeg": "mp3",
            "audio/mp4": "m4a",
            "audio/ogg": "ogg",
            "audio/flac": "flac",
        }.get(_media_type(upload), "webm")
        raw = f"speech.{extension}"
    return raw


async def _audio_bytes(upload: UploadFile) -> bytes:
    data = await upload.read(MAX_AUDIO_BYTES + 1)
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Audio file is too large",
        )
    if len(data) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Audio file is empty",
        )
    return data


def _as_dict(value: object) -> dict[str, object] | None:
    if not isinstance(value, dict):
        return None
    record: dict[str, object] = {}
    for key, item in value.items():
        if isinstance(key, str):
            record[key] = cast(object, item)
    return record


def _first(value: object) -> object | None:
    if isinstance(value, list) and len(value) > 0:
        return cast(object, value[0])
    return None


def _delta_text(payload: object) -> str:
    record = _as_dict(payload)
    if record is None:
        return ""
    choice = _as_dict(_first(record.get("choices")))
    if choice is None:
        return ""
    delta = _as_dict(choice.get("delta"))
    if delta is None:
        return ""
    content = delta.get("content")
    if isinstance(content, str):
        return content
    return ""


def _event(text: str) -> bytes:
    line = json.dumps({"delta": text}, ensure_ascii=False)
    return f"data: {line}\n\n".encode()


def _upstream_messages(body: ChatRequest) -> list[dict[str, str]]:
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(
        {"role": message.role, "content": message.content} for message in body.messages
    )
    return messages


@router.post("/voice/transcribe")
async def transcribe(file: UploadFile) -> TranscribeResponse:
    data = await _audio_bytes(file)
    key = groq_api_key()
    try:
        async with httpx2.AsyncClient(timeout=_TIMEOUT) as client:
            response = await client.post(
                f"{groq_base_url()}/audio/transcriptions",
                headers={"Authorization": f"Bearer {key}"},
                data={"model": TRANSCRIBE_MODEL},
                files={"file": (_filename(file), data, _media_type(file))},
            )
    except httpx2.HTTPError as exc:
        logger.warning("transcription upstream failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The speech service is unreachable",
        ) from exc
    if response.status_code >= 400:
        logger.warning("transcription upstream HTTP %s", response.status_code)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"The speech service returned HTTP {response.status_code}",
        )
    try:
        payload = cast(object, response.json())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The speech service returned an unreadable transcript",
        ) from exc
    record = _as_dict(payload)
    text = record.get("text") if record is not None else None
    if not isinstance(text, str):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The speech service returned an unreadable transcript",
        )
    return TranscribeResponse(text=text)


@router.post("/chat")
async def chat(body: ChatRequest) -> StreamingResponse:
    if not any(message.role == "user" for message in body.messages):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A user message is required",
        )
    key = groq_api_key()
    payload = {
        "model": chat_model(),
        "stream": True,
        "messages": _upstream_messages(body),
    }
    client = httpx2.AsyncClient(timeout=_TIMEOUT)
    try:
        request = client.build_request(
            "POST",
            f"{chat_base_url()}/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json=payload,
        )
        upstream = await client.send(request, stream=True)
    except httpx2.HTTPError as exc:
        await client.aclose()
        logger.warning("chat upstream failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The chat service is unreachable",
        ) from exc
    if upstream.status_code >= 400:
        code = upstream.status_code
        await upstream.aread()
        await upstream.aclose()
        await client.aclose()
        logger.warning("chat upstream HTTP %s", code)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"The chat service returned HTTP {code}",
        )

    async def events() -> AsyncIterator[bytes]:
        try:
            async for line in upstream.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line.removeprefix("data:").strip()
                if data == "[DONE]":
                    break
                try:
                    parsed = cast(object, json.loads(data))
                except json.JSONDecodeError:
                    continue
                delta = _delta_text(parsed)
                if delta:
                    yield _event(delta)
            yield b"data: [DONE]\n\n"
        finally:
            await upstream.aclose()
            await client.aclose()

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/voice/speak")
async def speak(body: SpeakRequest) -> Response:
    text = body.text.strip()
    if text == "":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Text is empty",
        )
    try:
        wav = await asyncio.to_thread(synthesize, text)
    except Exception as exc:
        logger.exception("speech synthesis failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Speech synthesis failed",
        ) from exc
    return Response(
        content=wav,
        media_type="audio/wav",
        headers={"Cache-Control": "no-store"},
    )
