import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { VoiceConsole } from "./voice-console";

class FakeAnalyser {
  fftSize = 2048;
  getByteTimeDomainData(data: Uint8Array): void {
    data.fill(160);
  }
  connect(): void {}
  disconnect(): void {}
}

class FakeSource {
  buffer: AudioBuffer | null = null;
  onended: (() => void) | null = null;
  connect(): void {}
  start(): void {
    this.onended?.();
  }
}

class FakeContext {
  state = "running";
  destination = {};
  resume(): Promise<void> {
    return Promise.resolve();
  }
  close(): Promise<void> {
    return Promise.resolve();
  }
  createMediaStreamSource(): { connect: () => void; disconnect: () => void } {
    return {
      connect() {},
      disconnect() {},
    };
  }
  createAnalyser(): FakeAnalyser {
    return new FakeAnalyser();
  }
  createBufferSource(): FakeSource {
    return new FakeSource();
  }
  decodeAudioData(): Promise<AudioBuffer> {
    return Promise.resolve({} as AudioBuffer);
  }
}

class FakeRecorder {
  state: RecordingState = "inactive";
  mimeType = "audio/webm";
  ondataavailable: ((event: BlobEvent) => void) | null = null;
  onstop: (() => void) | null = null;
  constructor(stream: MediaStream) {
    void stream;
  }
  start(): void {
    this.state = "recording";
  }
  stop(): void {
    this.state = "inactive";
    const data = new Blob(["audio-bytes"], { type: "audio/webm" });
    this.ondataavailable?.({ data } as BlobEvent);
    this.onstop?.();
  }
}

function sseResponse(chunks: string[]): Response {
  const encoder = new TextEncoder();
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk));
      }
      controller.close();
    },
  });
  return new Response(stream, {
    status: 200,
    headers: { "Content-Type": "text/event-stream" },
  });
}

function stubBrowser(fetchMock: ReturnType<typeof vi.fn>): void {
  vi.stubGlobal("fetch", fetchMock);
  vi.stubGlobal("MediaRecorder", FakeRecorder);
  vi.stubGlobal("AudioContext", FakeContext);
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: {
      getUserMedia: vi.fn(async () => ({
        getTracks: () => [{ stop() {} }],
      })),
    },
  });
}

function voiceFetch(): ReturnType<typeof vi.fn> {
  return vi.fn(async (url: string, init?: RequestInit) => {
    const target = String(url);
    const headers = new Headers(init?.headers);
    expect(headers.get("Authorization")).toBe("Bearer user-token");
    if (target.endsWith("/voice/transcribe")) {
      return Response.json({ text: "What can you help me with today?" });
    }
    if (target.endsWith("/chat")) {
      return sseResponse([
        'data: {"delta":"I can',
        ' help with that."}\n\n',
        "data: [DONE]\n\n",
      ]);
    }
    if (target.endsWith("/voice/speak")) {
      return new Response(new Uint8Array([82, 73, 70, 70]));
    }
    throw new Error(`unexpected ${target}`);
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

test("holding the button records, then shows the transcript and spoken reply", async () => {
  const fetchMock = voiceFetch();
  stubBrowser(fetchMock);
  render(<VoiceConsole accessToken="user-token" />);

  const button = screen.getByRole("button", { name: "Hold to talk" });
  fireEvent.pointerDown(button, { button: 0 });
  await act(async () => {
    await Promise.resolve();
  });
  expect(screen.getByTestId("voice-phase").textContent).toContain("Recording. Release to send.");
  expect(screen.getByRole("button", { name: "Release to send" }).getAttribute("aria-pressed")).toBe(
    "true",
  );

  fireEvent.pointerUp(button, { button: 0 });
  await waitFor(() => {
    expect(screen.getByText("I can help with that.")).toBeTruthy();
  });
  expect(screen.getByText("What can you help me with today?")).toBeTruthy();
  expect(screen.getByTestId("voice-phase").textContent).toContain("Ready. Hold to talk.");

  const urls = fetchMock.mock.calls.map((call) => String(call[0]));
  expect(urls.some((url) => url.endsWith("/voice/transcribe"))).toBe(true);
  expect(urls.some((url) => url.endsWith("/chat"))).toBe(true);
  expect(urls.some((url) => url.endsWith("/voice/speak"))).toBe(true);
  const chat = fetchMock.mock.calls.find((call) => String(call[0]).endsWith("/chat"));
  const chatBody = JSON.parse(String((chat?.[1] as RequestInit).body)) as {
    messages: { role: string; content: string }[];
  };
  expect(chatBody.messages).toEqual([
    { role: "user", content: "What can you help me with today?" },
  ]);
  const speak = fetchMock.mock.calls.find((call) => String(call[0]).endsWith("/voice/speak"));
  expect(JSON.parse(String((speak?.[1] as RequestInit).body))).toEqual({
    text: "I can help with that.",
  });
});

test("the space key is push to talk and does nothing while typing", async () => {
  const fetchMock = voiceFetch();
  stubBrowser(fetchMock);
  render(<VoiceConsole accessToken="user-token" />);

  const input = screen.getByLabelText("Type instead");
  fireEvent.keyDown(input, { code: "Space", key: " " });
  expect(screen.getByTestId("voice-phase").textContent).toContain("Ready. Hold to talk.");
  expect(fetchMock).not.toHaveBeenCalled();

  await act(async () => {
    window.dispatchEvent(new KeyboardEvent("keydown", { code: "Space", key: " ", bubbles: true }));
    await Promise.resolve();
  });
  expect(screen.getByTestId("voice-phase").textContent).toContain("Recording. Release to send.");
  await act(async () => {
    window.dispatchEvent(new KeyboardEvent("keyup", { code: "Space", key: " ", bubbles: true }));
  });

  await waitFor(() => {
    expect(screen.getByText("What can you help me with today?")).toBeTruthy();
  });
  expect(screen.getByText("I can help with that.")).toBeTruthy();
});

test("typing a message skips transcription", async () => {
  const fetchMock = voiceFetch();
  stubBrowser(fetchMock);
  render(<VoiceConsole accessToken="user-token" />);

  fireEvent.change(screen.getByLabelText("Type instead"), {
    target: { value: "Summarize my day" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));

  await waitFor(() => {
    expect(screen.getByText("I can help with that.")).toBeTruthy();
  });
  expect(screen.getByText("Summarize my day")).toBeTruthy();
  const urls = fetchMock.mock.calls.map((call) => String(call[0]));
  expect(urls.some((url) => url.endsWith("/voice/transcribe"))).toBe(false);
  const chat = fetchMock.mock.calls.find((call) => String(call[0]).endsWith("/chat"));
  const chatBody = JSON.parse(String((chat?.[1] as RequestInit).body)) as {
    messages: { content: string }[];
  };
  expect(chatBody.messages[0]?.content).toBe("Summarize my day");
});
