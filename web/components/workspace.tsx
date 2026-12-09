import { ConnectionStatus } from "./connection-status";
import { VoiceConsole } from "./voice-console";

export type Account = {
  id: string;
  email: string;
};

export type VisibleProfile = {
  id: string;
  displayName: string | null;
};

export function Workspace({
  account,
  profiles,
  accessToken,
}: {
  account: Account | null;
  profiles: VisibleProfile[] | null;
  accessToken: string;
}) {
  return (
    <main className="shell">
      <header className="masthead">
        <p className="kicker">Local workspace</p>
        <h1>Assistant</h1>
        <p className="lede">Hold to talk, or type. The reply is spoken back.</p>
      </header>
      <VoiceConsole accessToken={accessToken} />
      <section className="panel" aria-labelledby="account-heading">
        <h2 id="account-heading">Account</h2>
        <p className="target">
          From <code>GET /me</code>
        </p>
        {account ? (
          <>
            <p className="readout" data-testid="account-email">
              {account.email}
            </p>
            <p className="target">
              User id <code>{account.id}</code>
            </p>
          </>
        ) : (
          <p className="error" role="alert">
            The API did not return an account.
          </p>
        )}
      </section>
      <section className="panel" aria-labelledby="profiles-heading">
        <h2 id="profiles-heading">Profiles you can read</h2>
        {profiles === null ? (
          <p className="error" role="alert">
            Profiles could not be loaded.
          </p>
        ) : profiles.length === 0 ? (
          <p className="note">No profile row is visible.</p>
        ) : (
          <ul className="profile-list">
            {profiles.map((profile) => (
              <li key={profile.id}>
                <span>{profile.displayName ?? "Unnamed profile"}</span>
                <code>{profile.id}</code>
              </li>
            ))}
          </ul>
        )}
        <p className="actions">
          <a href="/sign-out">Sign out</a>
        </p>
      </section>
      <ConnectionStatus />
    </main>
  );
}
