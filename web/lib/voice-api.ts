import { apiBaseUrl } from "./api";

export type ChatMessage = {
  role: "user" | "assistant";
  content: string;
};

export class VoiceRequestError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "VoiceRequestError";
  }
}

async function failureMessage(response: Response, fallback: string): Promise<string> {
  if (response.status === 401) {
    return "Sign in again to use voice.";
  }
  try {
    const body: unknown = await response.json();
    if (typeof body === "object" && body !== null && "detail" in body) {
      const detail = body.detail;
      if (typeof detail === "string" && detail.length > 0) {
        return detail;
      }
    }
  } catch {
    // The error body was not JSON.
  }
  return fallback;
}

export async function transcribeAudio(accessToken: string, audio: Blob): Promise<string> {
  const form = new FormData();
  const media = audio.type.split(";", 1)[0] || "audio/webm";
  const extension = media.includes("wav") ? "wav" : "webm";
  form.append("file", audio, `speech.${extension}`);
  const response = await fetch(`${apiBaseUrl()}/voice/transcribe`, {
    method: "POST",
    headers: { Authorization: `Bearer ${accessToken}` },
    body: form,
  });
  if (!response.ok) {
    throw new VoiceRequestError(await failureMessage(response, "Transcription failed."));
  }
  const body: unknown = await response.json();
  if (typeof body !== "object" || body === null || !("text" in body) || typeof body.text !== "string") {
    throw new VoiceRequestError("Transcription failed.");
  }
  return body.text;
}

export async function streamChat(
  accessToken: string,
  messages: ChatMessage[],
  onDelta: (text: string) => void,
): Promise<string> {
  const response = await fetch(`${apiBaseUrl()}/chat`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${accessToken}`,
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify({ messages: messages.slice(-40) }),
  });
  if (!response.ok || response.body === null) {
    throw new VoiceRequestError(
      response.ok ? "The reply failed." : await failureMessage(response, "The reply failed."),
    );
  }
  return readDeltas(response.body, onDelta);
}

export async function readDeltas(
  body: ReadableStream<Uint8Array>,
  onDelta: (text: string) => void,
): Promise<string> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let full = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) {
      break;
    }
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";
    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed.startsWith("data:")) {
        continue;
      }
      const data = trimmed.slice(5).trim();
      if (data === "[DONE]") {
        return full;
      }
      let parsed: unknown;
      try {
        parsed = JSON.parse(data);
      } catch {
        throw new VoiceRequestError("The reply stream was unreadable.");
      }
      if (typeof parsed === "object" && parsed !== null && "delta" in parsed) {
        const delta = parsed.delta;
        if (typeof delta === "string" && delta.length > 0) {
          full += delta;
          onDelta(delta);
        }
      }
    }
  }
  return full;
}

export async function speakAudio(accessToken: string, text: string): Promise<ArrayBuffer> {
  const response = await fetch(`${apiBaseUrl()}/voice/speak`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${accessToken}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ text }),
  });
  if (!response.ok) {
    throw new VoiceRequestError(await failureMessage(response, "Speech synthesis failed."));
  }
  return response.arrayBuffer();
}
