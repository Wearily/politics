// A flat map of people by how much they agree: people who agree on more sit
// closer together. This is classical multidimensional scaling. The two
// directions of the map mean nothing by themselves; only distances do.

export type Sparse = Record<string, number>;   // axis id -> position, for the axes that are known

const MIN_SHARED = 3;   // two people are only compared when both have a position on this many axes

// Average gap between two people over the axes both have a position on, or
// null when they share too few to say.
export function gap(a: Sparse, b: Sparse): number | null {
  let total = 0, shared = 0;
  for (const axis in a) {
    if (axis in b) { total += Math.abs(a[axis] - b[axis]); shared += 1; }
  }
  return shared >= MIN_SHARED ? total / shared : null;
}

export function gaps(people: Sparse[]): (number | null)[][] {
  return people.map((a, i) => people.map((b, j) => (i === j ? 0 : gap(a, b))));
}

// Places each person on a plane so that distances on the plane follow the
// gaps as closely as two dimensions allow. Pairs that cannot be compared are
// given the average gap, which puts them neither close nor far.
export function layout(distance: (number | null)[][]): [number, number][] {
  const n = distance.length;
  if (n === 0) return [];
  if (n === 1) return [[0, 0]];
  const known = distance.flatMap((row, i) => row.filter((d, j) => j > i && d !== null)) as number[];
  const typical = known.length ? known.reduce((a, b) => a + b, 0) / known.length : 1;
  const squared = distance.map((row, i) => row.map((d, j) => (i === j ? 0 : (d ?? typical) ** 2)));
  const rowMean = squared.map((row) => row.reduce((a, b) => a + b, 0) / n);
  const allMean = rowMean.reduce((a, b) => a + b, 0) / n;
  const b = squared.map((row, i) => row.map((value, j) => -0.5 * (value - rowMean[i] - rowMean[j] + allMean)));

  const axes: number[][] = [];
  for (let k = 0; k < 2; k++) {
    // Largest remaining direction, by repeated multiplication from a fixed start.
    let v = Array.from({ length: n }, (_, i) => Math.sin(i * 12.9898 + k * 78.233) + 0.01);
    let strength = 0;
    for (let step = 0; step < 300; step++) {
      const next = b.map((row) => row.reduce((sum, value, j) => sum + value * v[j], 0));
      for (const earlier of axes) {
        const length = earlier.reduce((s, x) => s + x * x, 0) || 1;
        const along = next.reduce((s, x, i) => s + x * earlier[i], 0) / length;
        for (let i = 0; i < n; i++) next[i] -= along * earlier[i];
      }
      strength = Math.sqrt(next.reduce((s, x) => s + x * x, 0));
      if (strength < 1e-12) break;
      v = next.map((x) => x / strength);
    }
    const scale = Math.sqrt(Math.max(0, strength));
    axes.push(v.map((x) => x * scale));
  }
  return Array.from({ length: n }, (_, i) => [axes[0][i], axes[1][i]]);
}
