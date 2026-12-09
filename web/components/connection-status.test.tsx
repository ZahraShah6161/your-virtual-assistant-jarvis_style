import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { Workspace } from "./workspace";

const account = {
  id: "11111111-1111-1111-1111-111111111111",
  email: "a@example.com",
};

const profiles = [
  {
    id: "11111111-1111-1111-1111-111111111111",
    displayName: "User A",
  },
];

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

  render(<Workspace account={account} profiles={profiles} accessToken="test-token" />);

  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Assistant");
  expect(screen.getByTestId("account-email").textContent).toBe("a@example.com");
  expect(screen.getByText("User A")).toBeTruthy();

  await waitFor(() => {
    expect(screen.getByRole("status").textContent).toContain("Connected. API version 0.1.0.");
  });
  expect(fetchMock).toHaveBeenCalledWith("http://localhost:8000/health");
});
