import { redirect } from "next/navigation";
import { createClient } from "../../lib/supabase/server";
import { sendLink } from "./actions";

type SignInPageProps = {
  searchParams: Promise<{
    sent?: string;
    error?: string;
  }>;
};

function message(params: { sent?: string; error?: string }): {
  text: string;
  tone: "note" | "error";
} | null {
  if (params.sent === "1") {
    return { text: "Check your email for a sign-in link.", tone: "note" };
  }
  if (params.error === "link") {
    return { text: "That sign-in link is invalid or expired.", tone: "error" };
  }
  if (params.error === "email") {
    return { text: "Enter a valid email address.", tone: "error" };
  }
  if (params.error === "send") {
    return { text: "Could not send a sign-in link. Try again in a moment.", tone: "error" };
  }
  return null;
}

export default async function SignInPage({ searchParams }: SignInPageProps) {
  const supabase = await createClient();
  const { data } = await supabase.auth.getClaims();
  if (data?.claims) {
    redirect("/");
  }

  const params = await searchParams;
  const banner = message(params);

  return (
    <main className="shell">
      <header className="masthead">
        <p className="kicker">Sign in</p>
        <h1>Assistant</h1>
        <p className="lede">Email yourself a one-time sign-in link. New addresses are registered.</p>
      </header>
      <section className="panel" aria-labelledby="sign-in-heading">
        <h2 id="sign-in-heading">Email link</h2>
        {banner ? (
          <p className={banner.tone} role={banner.tone === "error" ? "alert" : "status"}>
            {banner.text}
          </p>
        ) : null}
        <form action={sendLink}>
          <label className="field" htmlFor="email">
            Email
            <input id="email" name="email" type="email" autoComplete="email" required />
          </label>
          <button type="submit">Email me a sign-in link</button>
        </form>
      </section>
    </main>
  );
}
