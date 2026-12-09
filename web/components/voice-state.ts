import type { ChatMessage } from "../lib/voice-api";

export type Phase = "idle" | "recording" | "transcribing" | "thinking" | "speaking";

export type VoiceState = {
  phase: Phase;
  error: string | null;
  liveReply: string;
  turns: ChatMessage[];
};

export type VoiceEvent =
  | { type: "press" }
  | { type: "release" }
  | { type: "cancel-recording" }
  | { type: "transcript"; text: string }
  | { type: "empty-transcript" }
  | { type: "submit-text"; text: string }
  | { type: "delta"; text: string }
  | { type: "reply-done" }
  | { type: "speak-ended" }
  | { type: "fail"; message: string };

export function initialVoiceState(): VoiceState {
  return { phase: "idle", error: null, liveReply: "", turns: [] };
}

function withAssistant(state: VoiceState): ChatMessage[] {
  const text = state.liveReply.trim();
  if (text === "") {
    return state.turns;
  }
  return [...state.turns, { role: "assistant", content: text }];
}

export function reduceVoice(state: VoiceState, event: VoiceEvent): VoiceState {
  switch (event.type) {
    case "press":
      if (state.phase !== "idle") {
        return state;
      }
      return { ...state, phase: "recording", error: null, liveReply: "" };
    case "release":
      if (state.phase !== "recording") {
        return state;
      }
      return { ...state, phase: "transcribing" };
    case "cancel-recording":
      if (state.phase !== "recording") {
        return state;
      }
      return { ...state, phase: "idle" };
    case "empty-transcript":
      if (state.phase !== "transcribing") {
        return state;
      }
      return { ...state, phase: "idle", error: "No speech was heard." };
    case "transcript": {
      const text = event.text.trim();
      if (state.phase !== "transcribing" || text === "") {
        return state;
      }
      return {
        ...state,
        phase: "thinking",
        error: null,
        liveReply: "",
        turns: [...state.turns, { role: "user", content: text }],
      };
    }
    case "submit-text": {
      const text = event.text.trim();
      if (state.phase !== "idle" || text === "") {
        return state;
      }
      return {
        ...state,
        phase: "thinking",
        error: null,
        liveReply: "",
        turns: [...state.turns, { role: "user", content: text }],
      };
    }
    case "delta":
      if (state.phase !== "thinking") {
        return state;
      }
      return { ...state, liveReply: state.liveReply + event.text };
    case "reply-done":
      if (state.phase !== "thinking") {
        return state;
      }
      if (state.liveReply.trim() === "") {
        return {
          ...state,
          phase: "idle",
          error: "The assistant returned an empty reply.",
        };
      }
      return { ...state, phase: "speaking" };
    case "speak-ended":
      if (state.phase !== "speaking") {
        return state;
      }
      return {
        ...state,
        phase: "idle",
        turns: withAssistant(state),
        liveReply: "",
      };
    case "fail": {
      const keep = state.phase === "thinking" || state.phase === "speaking";
      return {
        ...state,
        phase: "idle",
        error: event.message,
        turns: keep ? withAssistant(state) : state.turns,
        liveReply: "",
      };
    }
    default:
      return state;
  }
}
