"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent, type PointerEvent } from "react";
import { speakAudio, streamChat, transcribeAudio, type ChatMessage } from "../lib/voice-api";
import { initialVoiceState, reduceVoice, type Phase, type VoiceEvent } from "./voice-state";
import { Waveform } from "./waveform";

const PHASE_LABEL: Record<Phase, string> = {
  idle: "Ready. Hold to talk.",
  recording: "Recording. Release to send.",
  transcribing: "Transcribing.",
  thinking: "Assistant is replying.",
  speaking: "Speaking.",
};

function isTextField(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) {
    return false;
  }
  if (target.isContentEditable) {
    return true;
  }
  const tag = target.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
}

function microphoneMessage(error: unknown): string {
  if (error instanceof DOMException && error.name === "NotAllowedError") {
    return "Microphone permission was denied.";
  }
  if (error instanceof Error && error.message) {
    return error.message;
  }
  return "Could not use the microphone.";
}

function currentPhase(state: { phase: Phase }): Phase {
  return state.phase;
}

function dotClass(phase: Phase): string {
  if (phase === "recording" || phase === "speaking") {
    return "dot dot-connected";
  }
  return "dot";
}

export function VoiceConsole({ accessToken }: { accessToken: string }) {
  const [state, setState] = useState(initialVoiceState);
  const [draft, setDraft] = useState("");
  const [analyser, setAnalyser] = useState<AnalyserNode | null>(null);
  const stateRef = useRef(state);
  const session = useRef(0);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const audioRef = useRef<AudioContext | null>(null);
  const inputSource = useRef<{ disconnect: () => void } | null>(null);

  const setVoice = useCallback((event: VoiceEvent) => {
    const next = reduceVoice(stateRef.current, event);
    stateRef.current = next;
    setState(next);
  }, []);

  const getAudioContext = useCallback(() => {
    if (!audioRef.current || audioRef.current.state === "closed") {
      audioRef.current = new AudioContext();
    }
    return audioRef.current;
  }, []);

  const clearInputGraph = useCallback(() => {
    inputSource.current?.disconnect();
    inputSource.current = null;
    setAnalyser(null);
  }, []);

  const playReply = useCallback(
    async (text: string) => {
      const bytes = await speakAudio(accessToken, text);
      const context = getAudioContext();
      await context.resume();
      const buffer = await context.decodeAudioData(bytes.slice(0));
      const source = context.createBufferSource();
      source.buffer = buffer;
      const node = context.createAnalyser();
      node.fftSize = 2048;
      source.connect(node);
      node.connect(context.destination);
      setAnalyser(node);
      try {
        await new Promise<void>((resolve, reject) => {
          source.onended = () => {
            resolve();
          };
          try {
            source.start();
          } catch (error) {
            reject(error instanceof Error ? error : new Error("Playback failed."));
          }
        });
      } finally {
        setAnalyser(null);
      }
    },
    [accessToken, getAudioContext],
  );

  const runReply = useCallback(
    async (turns: ChatMessage[]) => {
      try {
        await streamChat(accessToken, turns, (delta) => {
          setVoice({ type: "delta", text: delta });
        });
        setVoice({ type: "reply-done" });
        if (stateRef.current.phase !== "speaking") {
          return;
        }
        await playReply(stateRef.current.liveReply);
        if (stateRef.current.phase === "speaking") {
          setVoice({ type: "speak-ended" });
        }
      } catch (error) {
        setVoice({
          type: "fail",
          message: error instanceof Error ? error.message : "The reply failed.",
        });
      }
    },
    [accessToken, playReply, setVoice],
  );

  const upload = useCallback(
    async (blob: Blob) => {
      if (blob.size === 0) {
        setVoice({ type: "empty-transcript" });
        return;
      }
      try {
        const text = await transcribeAudio(accessToken, blob);
        if (text.trim() === "") {
          setVoice({ type: "empty-transcript" });
          return;
        }
        setVoice({ type: "transcript", text });
        await runReply(stateRef.current.turns);
      } catch (error) {
        setVoice({
          type: "fail",
          message: error instanceof Error ? error.message : "Transcription failed.",
        });
      }
    },
    [accessToken, runReply, setVoice],
  );

  const stop = useCallback(() => {
    const recorder = recorderRef.current;
    if (recorder && recorder.state === "recording") {
      setVoice({ type: "release" });
      recorder.stop();
      return;
    }
    if (stateRef.current.phase === "recording") {
      session.current += 1;
      setVoice({ type: "cancel-recording" });
    }
  }, [setVoice]);

  const start = useCallback(async () => {
    if (stateRef.current.phase !== "idle") {
      return;
    }
    setVoice({ type: "press" });
    const id = session.current + 1;
    session.current = id;
    if (typeof MediaRecorder === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      setVoice({ type: "fail", message: "This browser cannot record audio." });
      return;
    }
    try {
      const context = getAudioContext();
      await context.resume();
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (session.current !== id || currentPhase(stateRef.current) !== "recording") {
        stream.getTracks().forEach((track) => {
          track.stop();
        });
        return;
      }
      const recorder = new MediaRecorder(stream);
      recorderRef.current = recorder;
      const chunks: Blob[] = [];
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          chunks.push(event.data);
        }
      };
      recorder.onstop = () => {
        stream.getTracks().forEach((track) => {
          track.stop();
        });
        clearInputGraph();
        const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
        void upload(blob);
      };
      const source = context.createMediaStreamSource(stream);
      const node = context.createAnalyser();
      node.fftSize = 2048;
      source.connect(node);
      inputSource.current = source;
      setAnalyser(node);
      recorder.start();
    } catch (error) {
      if (session.current === id) {
        setVoice({ type: "fail", message: microphoneMessage(error) });
      }
    }
  }, [clearInputGraph, getAudioContext, setVoice, upload]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.code !== "Space" || event.repeat || isTextField(event.target)) {
        return;
      }
      if (stateRef.current.phase !== "idle") {
        return;
      }
      event.preventDefault();
      void start();
    };
    const onKeyUp = (event: KeyboardEvent) => {
      if (event.code !== "Space" || stateRef.current.phase !== "recording") {
        return;
      }
      event.preventDefault();
      stop();
    };
    const onBlur = () => {
      stop();
    };
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);
    window.addEventListener("blur", onBlur);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
      window.removeEventListener("blur", onBlur);
    };
  }, [start, stop]);

  useEffect(() => {
    return () => {
      session.current += 1;
      const recorder = recorderRef.current;
      if (recorder && recorder.state === "recording") {
        recorder.onstop = null;
        recorder.ondataavailable = null;
        recorder.stop();
      }
      void audioRef.current?.close();
    };
  }, []);

  const onPointerDown = (event: PointerEvent<HTMLButtonElement>) => {
    if (event.button !== 0) {
      return;
    }
    const target = event.currentTarget;
    if (typeof target.setPointerCapture === "function") {
      try {
        target.setPointerCapture(event.pointerId);
      } catch {
        // jsdom does not implement capture.
      }
    }
    void start();
  };

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const text = draft.trim();
    if (text === "" || stateRef.current.phase !== "idle") {
      return;
    }
    setDraft("");
    void (async () => {
      await getAudioContext().resume();
      setVoice({ type: "submit-text", text });
      await runReply(stateRef.current.turns);
    })();
  };

  const streaming = state.phase === "thinking" || state.phase === "speaking";
  const busy = state.phase !== "idle";

  return (
    <section className="panel" aria-labelledby="voice-heading">
      <h2 id="voice-heading">Voice</h2>
      <p className="target">Hold the button or the Space key. Release to send.</p>
      <p className="readout" data-testid="voice-phase" aria-live="polite">
        <span className={dotClass(state.phase)} aria-hidden="true" />
        {PHASE_LABEL[state.phase]}
      </p>
      <Waveform analyser={analyser} active={state.phase === "recording" || state.phase === "speaking"} />
      <p className="actions">
        <button
          type="button"
          className="talk"
          data-testid="talk-button"
          aria-pressed={state.phase === "recording"}
          aria-keyshortcuts="Space"
          aria-describedby="talk-help"
          disabled={state.phase !== "idle" && state.phase !== "recording"}
          onPointerDown={onPointerDown}
          onPointerUp={(event) => {
            if (event.button !== 0) {
              return;
            }
            stop();
          }}
          onPointerCancel={() => {
            stop();
          }}
        >
          {state.phase === "recording" ? "Release to send" : "Hold to talk"}
        </button>
      </p>
      <p id="talk-help" className="note">
        Space talks unless the cursor is in the text field. You can also type.
      </p>
      {state.error ? (
        <p className="error" role="alert">
          {state.error}
        </p>
      ) : null}
      {state.turns.length === 0 && !streaming ? (
        <p className="note">Nothing said yet.</p>
      ) : (
        <ol className="thread" aria-label="Conversation" data-testid="transcript">
          {state.turns.map((turn, index) => (
            <li key={`${turn.role}-${index}`} className={`bubble bubble-${turn.role}`}>
              <span className="who">{turn.role === "user" ? "You" : "Assistant"}</span>
              <p>{turn.content}</p>
            </li>
          ))}
        </ol>
      )}
      {streaming ? (
        <p
          className="bubble bubble-assistant"
          aria-live="polite"
          aria-atomic="false"
          aria-busy={state.phase === "thinking"}
          data-testid="streaming-reply"
        >
          <span className="who">Assistant</span>
          {state.liveReply || "…"}
        </p>
      ) : null}
      <form className="composer" onSubmit={onSubmit}>
        <label className="field" htmlFor="typed-message">
          Type instead
          <input
            id="typed-message"
            name="message"
            type="text"
            autoComplete="off"
            value={draft}
            disabled={busy}
            onChange={(event) => {
              setDraft(event.target.value);
            }}
          />
        </label>
        <button type="submit" disabled={busy || draft.trim() === ""}>
          Send
        </button>
      </form>
    </section>
  );
}
