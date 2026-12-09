import { signOut } from "./actions";

export default function SignOutPage() {
  return (
    <main className="shell">
      <header className="masthead">
        <p className="kicker">Session</p>
        <h1>Sign out</h1>
        <p className="lede">End this session in this browser.</p>
      </header>
      <section className="panel" aria-labelledby="sign-out-heading">
        <h2 id="sign-out-heading">Confirm</h2>
        <form action={signOut}>
          <button type="submit">Sign out</button>
        </form>
      </section>
    </main>
  );
}
