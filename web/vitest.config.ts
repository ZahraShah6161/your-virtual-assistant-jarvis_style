import { defineConfig } from "vitest/config";

export default defineConfig({
  oxc: {
    jsx: {
      runtime: "automatic",
    },
  },
  test: {
    environment: "jsdom",
    env: {
      NEXT_PUBLIC_API_URL: "http://localhost:8000",
    },
    include: ["components/**/*.test.ts", "components/**/*.test.tsx"],
  },
});
