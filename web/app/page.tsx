import { ConnectionStatus } from "../components/connection-status";

export default function HomePage() {
  return (
    <main className="shell">
      <header className="masthead">
        <p className="kicker">Local workspace</p>
        <h1>Assistant</h1>
        <p className="lede">Live status of the API on this machine.</p>
      </header>
      <ConnectionStatus />
    </main>
  );
}
