import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import HomePage from "../app/page";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("shows the API as connected when health returns ok", async () => {
  const fetchMock = vi.fn(async () => {
    return {
      ok: true,
      json: async () => ({ status: "ok", version: "0.1.0" }),
    };
  });
  vi.stubGlobal("fetch", fetchMock as unknown as typeof fetch);

  render(<HomePage />);

  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Assistant");

  await waitFor(() => {
    expect(screen.getByRole("status").textContent).toContain("Connected. API version 0.1.0.");
  });
  expect(fetchMock).toHaveBeenCalledWith("http://localhost:8000/health");
});
