import Link from "next/link";

// The same bar on every page: the name goes home, and the three places people want next.
export function TopBar() {
  return (
    <nav className="topbar" aria-label="Site">
      <Link className="wordmark" href="/">Politics</Link>
      <span className="toplinks">
        <Link href="/races">Races</Link>
        <Link href="/ballot">My ballot</Link>
        <Link href="/quiz">Quiz</Link>
      </span>
    </nav>
  );
}
