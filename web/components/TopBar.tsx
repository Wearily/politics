import Link from "./Go";

// The same bar on every page: the name goes home, the places people want next, and the search.
export function TopBar() {
  return (
    <div className="top">
    <a className="skip" href="#content">Skip to content</a>
    <nav className="topbar" aria-label="Site">
      <Link className="wordmark" href="/">Politics</Link>
      <span className="toplinks">
        <Link href="/races">Races</Link>
        <Link href="/ballot">My ballot</Link>
        <Link href="/quiz">Quiz</Link>
        <Link href="/search" className="tosearch" aria-label="Search" title="Search">
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5" /><path d="M15.5 15.5 21 21" /></svg>
        </Link>
      </span>
    </nav>
    <span id="content" tabIndex={-1} />
    </div>
  );
}
