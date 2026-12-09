function requiredEnv(name: string): string {
  const value = process.env[name];
  if (!value) {
    throw new Error(`Missing ${name}`);
  }
  return value;
}

export function supabaseEnv(): { url: string; key: string } {
  return {
    url: requiredEnv("NEXT_PUBLIC_SUPABASE_URL"),
    key: requiredEnv("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY"),
  };
}
