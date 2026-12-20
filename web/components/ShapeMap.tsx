import Link from "next/link";
import { geoAlbersUsa, geoMercator, geoPath } from "d3-geo";
import type { Feature, FeatureCollection } from "geojson";
import { ZoomFrame } from "./ZoomFrame";

// A real map drawn once, when the site is built: each shape is a link, and it
// works with no script. ZoomFrame adds zooming, dragging and a name on hover.

// `href` null draws the shape muted, with its name but nowhere to go (a state with no race).
export type Shape = { href: string | null; label: string; short: string };

const WIDTH = 640;

// `districts` (the nation's map only): race id -> name of each district, for
// states that open into their districts in place.
export function ShapeMap({ shapes, describe, nation = false, name, districts }:
  { shapes: FeatureCollection; describe: (feature: Feature) => Shape | null; nation?: boolean; name: string; districts?: Record<string, string> }) {
  const height = nation ? 400 : 480;
  const projection = (nation ? geoAlbersUsa() : geoMercator()).fitSize([WIDTH, height], shapes);
  const draw = geoPath(projection);
  const items = shapes.features.flatMap((feature) => {
    const shape = describe(feature);
    const d = draw(feature);
    if (!shape || !d) return [];
    const [x, y] = draw.centroid(feature);
    const [[x0, y0], [x1, y1]] = draw.bounds(feature);
    // A number or letters only where the shape is big enough to hold them.
    const roomy = x1 - x0 > shape.short.length * 9 + 6 && y1 - y0 > 16 && draw.area(feature) > 380;
    // How far the map must be zoomed before a name fits a shape too small for it now.
    const need = Math.max((shape.short.length * 9 + 6) / (x1 - x0), 16 / (y1 - y0), Math.sqrt(380 / Math.max(draw.area(feature), 0.01)));
    const state = (feature.properties?.state as string | undefined) ?? null;
    return [{ ...shape, d, x, y, roomy, need: Math.round(need * 100) / 100, state,
              bounds: [x0, y0, x1, y1].map((n) => Math.round(n * 10) / 10) as [number, number, number, number] }];
  });
  // Small shapes are drawn last so a big neighbor never covers them.
  // States with more than one district open in place.
  const seats = new Map<string, number>();
  for (const race of Object.keys(districts ?? {})) seats.set(race.slice(0, 2).toUpperCase(), (seats.get(race.slice(0, 2).toUpperCase()) ?? 0) + 1);
  const opens = (state: string | null) => !!state && (seats.get(state) ?? 0) > 1;
  const detail = districts && nation ? {
    scale: projection.scale(), translate: projection.translate(), labels: districts,
    states: items.filter((item) => opens(item.state)).map((item) => ({ code: item.state!, bounds: item.bounds })),
  } : undefined;
  return (
    <ZoomFrame width={WIDTH} height={height} name={name} detail={detail}>
      {items.filter((item) => item.href === null).map((item) => (
        <g key={item.short} className="off" data-tip={item.label}>
          <path d={item.d} />
          {item.roomy && <text x={item.x} y={item.y} textAnchor="middle" dominantBaseline="central">{item.short}</text>}
        </g>
      ))}
      {items.filter((item) => item.href !== null).map((item) => (
        <Link key={item.href + item.short} href={item.href!} aria-label={item.label} draggable={false} data-state={detail && opens(item.state) ? item.state : undefined}>
          <path d={item.d} id={detail && opens(item.state) ? `shape-${item.state}` : undefined} />
          {item.roomy
            ? <text x={item.x} y={item.y} textAnchor="middle" dominantBaseline="central">{item.short}</text>
            : Number.isFinite(item.x) && <text x={item.x} y={item.y} textAnchor="middle" dominantBaseline="central" data-k={item.need} style={{ display: "none" }}>{item.short}</text>}
        </Link>
      ))}
    </ZoomFrame>
  );
}
