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

// The gap is the same both ways round, so each pair is worked out once.
export function gaps(people: Sparse[]): (number | null)[][] {
  const axes = [...new Set(people.flatMap((person) => Object.keys(person)))], width = axes.length;
  const flat = Float64Array.from({ length: people.length * width }, (_, at) => people[Math.floor(at / width)][axes[at % width]] ?? NaN);
  const table: (number | null)[][] = people.map(() => new Array(people.length).fill(0));
  for (let i = 0; i < people.length; i++) {
    for (let j = i + 1; j < people.length; j++) {
      let total = 0, shared = 0;
      for (let a = i * width, b = j * width, end = a + width; a < end; a++, b++) {
        const apart = Math.abs(flat[a] - flat[b]);
        if (apart === apart) { total += apart; shared += 1; }      // not a number when either is unknown
      }
      table[i][j] = table[j][i] = shared >= MIN_SHARED ? total / shared : null;
    }
  }
  return table;
}

// Places each person on a plane so that distances on the plane follow the
// gaps as closely as two dimensions allow. Pairs that cannot be compared are
// given the average gap, which puts them neither close nor far.
export function layout(distance: (number | null)[][]): [number, number][] {
  const n = distance.length;
  if (n === 0) return [];
  if (n === 1) return [[0, 0]];
  let sum = 0, pairs = 0;
  for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) { const d = distance[i][j]; if (d !== null) { sum += d; pairs += 1; } }
  const typical = pairs ? sum / pairs : 1;
  // One flat table of numbers: with hundreds of people this runs many times faster than rows of rows.
  const table = new Float64Array(n * n), rowMean = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    for (let j = 0; j < n; j++) {
      const squared = i === j ? 0 : (distance[i][j] ?? typical) ** 2;
      table[i * n + j] = squared;
      rowMean[i] += squared / n;
    }
  }
  const allMean = rowMean.reduce((a, b) => a + b, 0) / n;
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) table[i * n + j] = -0.5 * (table[i * n + j] - rowMean[i] - rowMean[j] + allMean);

  const axes: Float64Array[] = [];
  for (let k = 0; k < 2; k++) {
    // Largest remaining direction, by repeated multiplication from a fixed start.
    let v = Float64Array.from({ length: n }, (_, i) => Math.sin(i * 12.9898 + k * 78.233) + 0.01);
    let strength = 0;
    for (let step = 0; step < 300; step++) {
      const next = new Float64Array(n);
      for (let i = 0; i < n; i++) {
        let total = 0;
        for (let j = 0, at = i * n; j < n; j++, at++) total += table[at] * v[j];
        next[i] = total;
      }
      for (const earlier of axes) {
        let length = 0, along = 0;
        for (let i = 0; i < n; i++) { length += earlier[i] * earlier[i]; along += next[i] * earlier[i]; }
        for (let i = 0; i < n; i++) next[i] -= (along / (length || 1)) * earlier[i];
      }
      let size = 0;
      for (let i = 0; i < n; i++) size += next[i] * next[i];
      strength = Math.sqrt(size);
      if (strength < 1e-12) break;
      let moved = 0;
      for (let i = 0; i < n; i++) { next[i] /= strength; moved = Math.max(moved, Math.abs(next[i] - v[i])); }
      v = next;
      if (moved < 1e-5) break;      // settled: more steps would not move a dot
    }
    const scale = Math.sqrt(Math.max(0, strength));
    axes.push(v.map((x) => x * scale));
  }
  return Array.from({ length: n }, (_, i) => [axes[0][i], axes[1][i]]);
}
