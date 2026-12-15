import Link from "next/link";

export default function Landing() {
  return (
    <main className="page landing">
      <Link className="wordmark" href="/">Politics</Link>
      <h1>See where you stand, issue by issue.</h1>
      <p className="lede">Thirteen questions, about three minutes. No sign-up, and your answers stay on this device.</p>
      <Link className="primary" href="/quiz">Start</Link>
      <Link className="secondary" href="/races">Browse the 2026 Senate races</Link>
    </main>
  );
}
