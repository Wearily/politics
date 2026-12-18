"use client";

import { useEffect, useState } from "react";

// Jump links that stay at the top of a long page and show which part is on screen.
export function SectionNav({ items }: { items: { id: string; label: string }[] }) {
  const [current, setCurrent] = useState(items[0]?.id ?? "");
  useEffect(() => {
    const seen = new IntersectionObserver((entries) => {
      for (const entry of entries) if (entry.isIntersecting) setCurrent(entry.target.id);
    }, { rootMargin: "-20% 0px -70% 0px" });
    for (const item of items) {
      const part = document.getElementById(item.id);
      if (part) seen.observe(part);
    }
    return () => seen.disconnect();
  }, [items]);
  return (
    <nav className="jump" aria-label="On this page">
      {items.map((item) => (
        <a key={item.id} href={`#${item.id}`} aria-current={current === item.id ? "true" : undefined}>{item.label}</a>
      ))}
    </nav>
  );
}
