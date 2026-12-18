import Link from "next/link";

// Which set of races is on screen, and the way to the others.
const CHAMBERS = [{ id: "senate", label: "Senate", href: "/races" }, { id: "house", label: "House", href: "/house" }];

export function Chambers({ current }: { current: string }) {
  return (
    <nav className="chambers" aria-label="Which races">
      {CHAMBERS.map((item) => (
        <Link key={item.id} href={item.href} aria-current={item.id === current ? "page" : undefined}>{item.label}</Link>
      ))}
    </nav>
  );
}
