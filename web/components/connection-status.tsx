"use client";

import { useCallback, useEffect, useState } from "react";

type Connection = "checking" | "connected" | "disconnected";

type Health = {
  status: string;
  version: string;
};

function apiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_URL;
  if (configured && configured.length > 0) {
    return configured.replace(/\/$/, "");
  }
  return "http://localhost:8000";
}

function readHealth(value: unknown): Health | null {
  if (typeof value !== "object" || value === null) {
    return null;
  }
  const record = value as Record<string, unknown>;
  if (typeof record.status !== "string" || typeof record.version !== "string") {
    return null;
  }
  return { status: record.status, version: record.version };
}

function statusMessage(connection: Connection, version: string | null): string {
  if (connection === "connected" && version) {
    return `Connected. API version ${version}.`;
  }
  if (connection === "disconnected") {
    return "Disconnected. The API is not reachable.";
  }
  return "Checking the API connection.";
}

export function ConnectionStatus() {
  const healthUrl = `${apiBaseUrl()}/health`;
  const [connection, setConnection] = useState<Connection>("checking");
  const [version, setVersion] = useState<string | null>(null);

  const check = useCallback(async () => {
    try {
      const response = await fetch(healthUrl);
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      const health = readHealth(await response.json());
      if (!health || health.status !== "ok") {
        throw new Error("Unexpected health payload");
      }
      setConnection("connected");
      setVersion(health.version);
    } catch {
      setConnection("disconnected");
      setVersion(null);
    }
  }, [healthUrl]);

  useEffect(() => {
    const tick = () => {
      void check();
    };
    const timeout = window.setTimeout(tick, 0);
    const interval = window.setInterval(tick, 5000);
    return () => {
      window.clearTimeout(timeout);
      window.clearInterval(interval);
    };
  }, [check]);

  return (
    <section className="panel" aria-labelledby="connection-heading">
      <h2 id="connection-heading">Connection</h2>
      <p className="target">
        Polling <code>{healthUrl}</code>
      </p>
      <p
        className={`readout readout-${connection}`}
        role="status"
        aria-live="polite"
        aria-busy={connection === "checking"}
      >
        <span className={`dot dot-${connection}`} aria-hidden="true" />
        {statusMessage(connection, version)}
      </p>
      <button type="button" onClick={() => void check()} aria-label="Recheck API connection">
        Recheck
      </button>
    </section>
  );
}
