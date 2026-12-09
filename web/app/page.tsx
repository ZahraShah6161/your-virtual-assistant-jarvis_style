import { redirect } from "next/navigation";
import { Workspace, type Account, type VisibleProfile } from "../components/workspace";
import { apiBaseUrl } from "../lib/api";
import { createClient } from "../lib/supabase/server";

function readAccount(value: unknown): Account | null {
  if (typeof value !== "object" || value === null) {
    return null;
  }
  const record = value as Record<string, unknown>;
  if (typeof record.id !== "string" || typeof record.email !== "string") {
    return null;
  }
  if (record.id.length === 0 || record.email.length === 0) {
    return null;
  }
  return { id: record.id, email: record.email };
}

function readProfiles(value: unknown): VisibleProfile[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value.flatMap((item) => {
    if (typeof item !== "object" || item === null) {
      return [];
    }
    const record = item as Record<string, unknown>;
    if (typeof record.id !== "string" || record.id.length === 0) {
      return [];
    }
    const displayName = record.display_name;
    if (displayName !== null && typeof displayName !== "string") {
      return [];
    }
    return [{ id: record.id, displayName }];
  });
}

async function loadAccount(accessToken: string): Promise<Account | null> {
  try {
    const response = await fetch(`${apiBaseUrl()}/me`, {
      headers: { Authorization: `Bearer ${accessToken}` },
      cache: "no-store",
    });
    if (!response.ok) {
      return null;
    }
    return readAccount(await response.json());
  } catch {
    return null;
  }
}

export default async function HomePage() {
  const supabase = await createClient();
  const { data: claims } = await supabase.auth.getClaims();
  if (!claims?.claims) {
    redirect("/sign-in");
  }

  const { data: sessionData } = await supabase.auth.getSession();
  const accessToken = sessionData.session?.access_token;
  if (!accessToken) {
    redirect("/sign-in");
  }

  const account = await loadAccount(accessToken);
  const { data, error } = await supabase.from("profiles").select("id, display_name");
  const profiles = error ? null : readProfiles(data);

  return <Workspace account={account} profiles={profiles} accessToken={accessToken} />;
}
