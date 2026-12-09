import { expect, test } from "vitest";
import { initialVoiceState, reduceVoice, type VoiceEvent, type VoiceState } from "./voice-state";

function apply(events: VoiceEvent[], start: VoiceState = initialVoiceState()): VoiceState {
  return events.reduce(reduceVoice, start);
}

test("hold then release moves from idle to recording to transcribing", () => {
  const recording = apply([{ type: "press" }]);
  expect(recording.phase).toBe("recording");
  expect(recording.error).toBeNull();

  const transcribing = apply([{ type: "release" }], recording);
  expect(transcribing.phase).toBe("transcribing");
});

test("press and release are ignored outside their phases", () => {
  const idle = initialVoiceState();
  expect(reduceVoice(idle, { type: "release" })).toBe(idle);
  const recording = reduceVoice(idle, { type: "press" });
  expect(reduceVoice(recording, { type: "press" })).toBe(recording);
  const thinking = apply([
    { type: "submit-text", text: "Hello" },
  ]);
  expect(reduceVoice(thinking, { type: "press" })).toBe(thinking);
  expect(reduceVoice(thinking, { type: "release" })).toBe(thinking);
});

test("a transcript streams into a spoken reply and then lands in the thread", () => {
  const done = apply([
    { type: "press" },
    { type: "release" },
    { type: "transcript", text: "  What can you help me with today?  " },
    { type: "delta", text: "I can help" },
    { type: "delta", text: " with that." },
    { type: "reply-done" },
    { type: "speak-ended" },
  ]);

  expect(done.phase).toBe("idle");
  expect(done.liveReply).toBe("");
  expect(done.turns).toEqual([
    { role: "user", content: "What can you help me with today?" },
    { role: "assistant", content: "I can help with that." },
  ]);
});

test("the reply stays visible while it is spoken", () => {
  const speaking = apply([
    { type: "submit-text", text: "Hello" },
    { type: "delta", text: "Hi." },
    { type: "reply-done" },
  ]);
  expect(speaking.phase).toBe("speaking");
  expect(speaking.liveReply).toBe("Hi.");
  expect(speaking.turns).toEqual([{ role: "user", content: "Hello" }]);
});

test("text submit skips recording and keeps earlier turns", () => {
  const first = apply([
    { type: "submit-text", text: "Hello" },
    { type: "delta", text: "Hi." },
    { type: "reply-done" },
    { type: "speak-ended" },
  ]);
  const second = apply([{ type: "submit-text", text: "And next?" }], first);
  expect(second.phase).toBe("thinking");
  expect(second.turns.map((turn) => turn.content)).toEqual(["Hello", "Hi.", "And next?"]);
});

test("blank text and an empty transcript do not start a reply", () => {
  const idle = initialVoiceState();
  expect(reduceVoice(idle, { type: "submit-text", text: "   " })).toBe(idle);
  const missed = apply([
    { type: "press" },
    { type: "release" },
    { type: "empty-transcript" },
  ]);
  expect(missed.phase).toBe("idle");
  expect(missed.error).toBe("No speech was heard.");
  expect(missed.turns).toEqual([]);
});

test("an empty model reply is an error and is not spoken", () => {
  const empty = apply([
    { type: "submit-text", text: "Hello" },
    { type: "reply-done" },
  ]);
  expect(empty.phase).toBe("idle");
  expect(empty.error).toBe("The assistant returned an empty reply.");
  expect(empty.turns).toEqual([{ role: "user", content: "Hello" }]);
});

test("a failure while speaking keeps the reply text", () => {
  const failed = apply([
    { type: "submit-text", text: "Hello" },
    { type: "delta", text: "Hi." },
    { type: "reply-done" },
    { type: "fail", message: "Speech synthesis failed." },
  ]);
  expect(failed.phase).toBe("idle");
  expect(failed.error).toBe("Speech synthesis failed.");
  expect(failed.turns).toEqual([
    { role: "user", content: "Hello" },
    { role: "assistant", content: "Hi." },
  ]);
});

test("cancelling a hold returns to idle without a turn", () => {
  const cancelled = apply([{ type: "press" }, { type: "cancel-recording" }]);
  expect(cancelled.phase).toBe("idle");
  expect(cancelled.turns).toEqual([]);
});

test("deltas are ignored once the reply is being spoken", () => {
  const speaking = apply([
    { type: "submit-text", text: "Hello" },
    { type: "delta", text: "Hi." },
    { type: "reply-done" },
  ]);
  expect(reduceVoice(speaking, { type: "delta", text: " more" })).toBe(speaking);
});
