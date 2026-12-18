import Link from "next/link";
import { geoAlbersUsa, geoMercator, geoPath } from "d3-geo";
import type { Feature, FeatureCollection } from "geojson";

// A real map drawn once, when the site is built: each shape is a link.
// No script runs in the browser for it.

export type Shape = { href: string; label: string; short: string };

const WIDTH = 640;

export function ShapeMap({ shapes, describe, nation = false, name }:
  { shapes: FeatureCollection; describe: (feature: Feature) => Shape | null; nation?: boolean; name: string }) {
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
    return [{ ...shape, d, x, y, roomy }];
  });
  // Small shapes are drawn last so a big neighbour never covers them.
  return (
    <svg className="shapemap" viewBox={`0 0 ${WIDTH} ${height}`} role="group" aria-label={name}>
      {items.map((item) => (
        <Link key={item.href + item.short} href={item.href} aria-label={item.label}>
          <title>{item.label}</title>
          <path d={item.d} />
          {item.roomy && <text x={item.x} y={item.y} textAnchor="middle" dominantBaseline="central">{item.short}</text>}
        </Link>
      ))}
    </svg>
  );
}
