"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { at } from "../lib/base";

type Tile = { state: string; column: number; row: number; name: string; raceId: string | null; label: string; href?: string };
type Status = "counting" | "projected" | "final";

const REFRESH_MS = 60_000;
const WORDS: Record<Status, string> = { counting: "counting", projected: "projected", final: "final" };

// The map of state squares. Squares pick up a status while results are coming in.
export function RaceTiles({ tiles, what = "Senate race" }: { tiles: Tile[]; what?: string }) {
  const [status, setStatus] = useState<Record<string, Status>>({});

  useEffect(() => {
    let stopped = false;
    const load = () => fetch(at("/data/results/index.json"), { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => { if (!stopped && data) setStatus(data.races); })
      .catch(() => {});
    load();
    const timer = setInterval(load, REFRESH_MS);
    return () => { stopped = true; clearInterval(timer); };
  }, []);

  const seen = new Set(Object.values(status));
  return (
    <>
      <div className="tiles" role="group" aria-label={`Map of states with a ${what}`}>
        {tiles.map((tile) => {
          const style = { gridColumn: tile.column + 1, gridRow: tile.row + 1 };
          if (!tile.raceId && !tile.href) return <span key={tile.state} className="tile" style={style} aria-hidden="true">{tile.state}</span>;
          const now = tile.raceId ? status[tile.raceId] : undefined;
          return (
            <Link key={tile.state} href={tile.href ?? `/race/${tile.raceId}`} className={`tile on${now ? ` t-${now}` : ""}`} style={style}
                  aria-label={`${tile.label}${now ? `, ${WORDS[now]}` : ""}`}>{tile.state}</Link>
          );
        })}
      </div>
      <div className="key">
        <span><b className="swatch on" /> {what} in 2026</span>
        {seen.has("counting") && <span><b className="swatch on t-counting" /> Counting</span>}
        {seen.has("projected") && <span><b className="swatch on t-projected" /> Projected</span>}
        {tiles.some((tile) => !tile.raceId && !tile.href) && <span><b className="swatch" /> No race</span>}
      </div>
    </>
  );
}
