"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { ReactNode, PointerEvent as ReactPointerEvent } from "react";
import Link from "./Go";
import { geoAlbersUsa, geoPath } from "d3-geo";
import type { FeatureCollection } from "geojson";
import { Minus, Plus, RotateCcw } from "lucide-react";
import { spoken } from "../lib/places";
import { at } from "../lib/base";

// Wraps a map drawn at build time so it can be zoomed and dragged: pinch or
// the buttons, Ctrl + wheel (any wheel once zoomed in), drag to move. The
// name of the shape under the pointer is shown beside it.

const MAX = 40;
const DISTRICTS_FROM = 2.2;       // zoom at which district lines appear
const DISTRICTS_UNTIL = 1.4;      // and the zoom below which they go again

// The nation's map can open into districts: which states have more than one,
// where each sits on the map, and how the map was projected.
export type Detail = {
  scale: number; translate: [number, number];
  states: { code: string; bounds: [number, number, number, number] }[];
  labels: Record<string, string>;        // race id -> what to call the district
  year?: number;                          // added to the race ids in links, for an election after the first on file
};
type District = { race: string; d: string; x: number; y: number; short: string; label: string; need: number };
type View = { k: number; x: number; y: number };
const HOME: View = { k: 1, x: 0, y: 0 };

// `fixed` is drawn over the map and does not move with it; it is hidden while zoomed in.
export function ZoomFrame({ width, height, name, children, detail, fixed }: { width: number; height: number; name: string; children: ReactNode; detail?: Detail; fixed?: ReactNode }) {
  const [districts, setDistricts] = useState<Record<string, District[]>>({});
  const [flying, setFlying] = useState(false);
  const asked = useRef(new Set<string>());
  const [view, setView] = useState<View>(HOME);
  const [tip, setTip] = useState<{ text: string; x: number; y: number } | null>(null);
  const svg = useRef<SVGSVGElement>(null);
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const dragged = useRef(false);
  const start = useRef<{ view: View; x: number; y: number; gap: number } | null>(null);

  const clamp = useCallback((next: View): View => {
    const k = Math.min(MAX, Math.max(1, next.k));
    return { k, x: Math.min(0, Math.max(width * (1 - k), next.x)), y: Math.min(0, Math.max(height * (1 - k), next.y)) };
  }, [width, height]);

  // A point on the screen, in the map's own units.
  const point = useCallback((clientX: number, clientY: number) => {
    const box = svg.current!.getBoundingClientRect();
    return { x: ((clientX - box.left) / box.width) * width, y: ((clientY - box.top) / box.height) * height };
  }, [width, height]);

  const zoomAt = useCallback((factor: number, at?: { x: number; y: number }) => {
    setView((now) => {
      const k = Math.min(MAX, Math.max(1, now.k * factor));
      const c = at ?? { x: width / 2, y: height / 2 };
      return clamp({ k, x: c.x - ((c.x - now.x) / now.k) * k, y: c.y - ((c.y - now.y) / now.k) * k });
    });
  }, [clamp, width, height]);

  // A state's districts, drawn with the projection the states were drawn with.
  const open = useCallback((code: string) => {
    if (!detail || asked.current.has(code)) return;
    asked.current.add(code);
    fetch(at(`/maps/cd/${code.toLowerCase()}.json`)).then((r) => r.json()).then((shapes: FeatureCollection) => {
      const draw = geoPath(geoAlbersUsa().scale(detail.scale).translate(detail.translate));
      const found = shapes.features.flatMap((feature) => {
        const d = draw(feature);
        const race = feature.properties?.race as string;
        if (!d || !detail.labels[race]) return [];
        const [x, y] = draw.centroid(feature);
        const [[x0, y0], [x1, y1]] = draw.bounds(feature);
        const short = String(Number(feature.properties?.district));
        const need = Math.max((short.length * 9 + 6) / (x1 - x0), 16 / (y1 - y0), Math.sqrt(380 / Math.max(draw.area(feature), 0.0001)));
        return [{ race, d, x, y, short, label: detail.labels[race], need }];
      });
      setDistricts((now) => ({ ...now, [code]: found }));
    }).catch(() => asked.current.delete(code));
  }, [detail]);

  const flyTo = useCallback(([x0, y0, x1, y1]: [number, number, number, number]) => {
    const k = Math.min(MAX, 0.85 * Math.min(width / (x1 - x0), height / (y1 - y0)));
    setFlying(true);
    setView(clamp({ k, x: width / 2 - (k * (x0 + x1)) / 2, y: height / 2 - (k * (y0 + y1)) / 2 }));
    window.setTimeout(() => setFlying(false), 600);
  }, [clamp, width, height]);

  // Zoomed in by hand: open whichever states are on screen.
  useEffect(() => {
    if (!detail || view.k < DISTRICTS_FROM) return;
    const left = -view.x / view.k, top = -view.y / view.k, right = left + width / view.k, bottom = top + height / view.k;
    for (const state of detail.states) {
      const [x0, y0, x1, y1] = state.bounds;
      if (x0 < right && x1 > left && y0 < bottom && y1 > top) open(state.code);
    }
  }, [detail, view, width, height, open]);

  // The wheel listener must be able to stop the page from scrolling, which React's own cannot.
  const zoomed = view.k > 1;
  useEffect(() => {
    const node = svg.current;
    if (!node) return;
    const onWheel = (event: WheelEvent) => {
      if (!event.ctrlKey && !event.metaKey && !zoomed) return;
      event.preventDefault();
      zoomAt(Math.exp(-event.deltaY * (event.ctrlKey ? 0.01 : 0.002)), point(event.clientX, event.clientY));
    };
    node.addEventListener("wheel", onWheel, { passive: false });
    return () => node.removeEventListener("wheel", onWheel);
  }, [zoomed, zoomAt, point]);

  // Names that did not fit appear once the shape has grown enough to hold them.
  useEffect(() => {
    svg.current?.querySelectorAll<SVGTextElement>("text[data-k]").forEach((label) => {
      label.style.display = view.k >= Number(label.dataset.k) ? "" : "none";
    });
  }, [view.k, districts]);

  const gapAndMiddle = () => {
    const [a, b] = [...pointers.current.values()];
    return { gap: Math.hypot(a.x - b.x, a.y - b.y), x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
  };
  const begin = () => {
    const held = [...pointers.current.values()];
    const two = held.length > 1 ? gapAndMiddle() : null;
    start.current = { view, x: two ? two.x : held[0].x, y: two ? two.y : held[0].y, gap: two ? two.gap : 0 };
  };
  const down = (event: ReactPointerEvent) => {
    pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (pointers.current.size === 1) dragged.current = false;
    begin();
  };
  const move = (event: ReactPointerEvent) => {
    const under = (event.target as Element).closest?.("a, [data-tip]");
    const label = under?.getAttribute("aria-label") ?? under?.getAttribute("data-tip");
    if (event.pointerType === "mouse") {
      const box = svg.current!.getBoundingClientRect();
      setTip(label && !pointers.current.size ? { text: label, x: event.clientX - box.left, y: event.clientY - box.top } : null);
    }
    if (!pointers.current.has(event.pointerId) || !start.current) return;
    pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
    const from = start.current;
    const scale = width / svg.current!.getBoundingClientRect().width;
    if (pointers.current.size > 1) {
      const now = gapAndMiddle();
      const k = Math.min(MAX, Math.max(1, from.view.k * (now.gap / (from.gap || 1))));
      const anchor = point(from.x, from.y), to = point(now.x, now.y);
      dragged.current = true;
      setView(clamp({ k, x: to.x - ((anchor.x - from.view.x) / from.view.k) * k, y: to.y - ((anchor.y - from.view.y) / from.view.k) * k }));
    } else if (from.view.k > 1) {
      const dx = event.clientX - from.x, dy = event.clientY - from.y;
      if (Math.hypot(dx, dy) > 4) dragged.current = true;
      if (dragged.current) setView(clamp({ k: from.view.k, x: from.view.x + dx * scale, y: from.view.y + dy * scale }));
    }
  };
  const up = (event: ReactPointerEvent) => {
    pointers.current.delete(event.pointerId);
    if (pointers.current.size) begin(); else start.current = null;
  };

  return (
    <div className="zoommap">
      <svg ref={svg} className={`shapemap${zoomed ? " zoomed" : ""}`} viewBox={`0 0 ${width} ${height}`} role="group" aria-label={name}
           style={{ touchAction: zoomed ? "none" : "pan-y", ["--k" as string]: view.k }}
           onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}
           onPointerLeave={(event) => { setTip(null); if (event.pointerType === "mouse") up(event); }}
           onClickCapture={(event) => {
             if (dragged.current) { event.preventDefault(); event.stopPropagation(); dragged.current = false; return; }
             // A state with several districts opens in place instead of leaving the page.
             const code = (event.target as Element).closest?.("a[data-state]")?.getAttribute("data-state");
             const state = code && detail?.states.find((item) => item.code === code);
             if (state && !event.metaKey && !event.ctrlKey) {
               event.preventDefault(); event.stopPropagation();
               open(state.code);
               flyTo(state.bounds);
               setTip(null);
             }
           }}
           onDragStart={(event) => event.preventDefault()}>
        <g style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.k})`, transition: flying ? "transform 0.55s ease" : undefined }}>
          {children}
          {view.k >= DISTRICTS_UNTIL && Object.entries(districts).map(([code, list]) => (
            <g key={code} className="districts">
              {list.map((item) => (
                <Link key={item.race} href={`/race/${item.race}${detail?.year ? `-${detail.year}` : ""}`} aria-label={spoken(item.label, item.short)} draggable={false}>
                  <path d={item.d} />
                  <text x={item.x} y={item.y} textAnchor="middle" dominantBaseline="central" data-k={item.need}
                        style={{ display: view.k >= item.need ? undefined : "none" }}>{item.short}</text>
                </Link>
              ))}
              {/* the state's own outline again, on top, so states stay apart from districts */}
              <use href={`#shape-${code}`} className="outline" />
            </g>
          ))}
        </g>
        {!zoomed && fixed}
      </svg>
      {tip && <span className="maptip" style={{ left: tip.x, top: tip.y }}>{tip.text}</span>}
      <div className="mapbar">
        <p className="soft small">{detail ? (zoomed ? "Tap a district. Drag to move." : "Tap a state to see its districts.") : zoomed ? "Drag to move." : ""}</p>
        <div className="mapkeys">
          <button type="button" onClick={() => zoomAt(1.6)} disabled={view.k >= MAX} aria-label="Zoom in"><Plus size={18} aria-hidden="true" /></button>
          <button type="button" onClick={() => zoomAt(1 / 1.6)} disabled={!zoomed} aria-label="Zoom out"><Minus size={18} aria-hidden="true" /></button>
          <button type="button" onClick={() => setView(HOME)} disabled={!zoomed} aria-label="Show the whole map"><RotateCcw size={16} aria-hidden="true" /></button>
        </div>
      </div>
    </div>
  );
}
