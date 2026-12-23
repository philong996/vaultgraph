// One continent's shape: its provinces grown cell by cell over a scatter of Voronoi cells.
// Each province after the first starts on a border of those before it, so a continent is one
// piece whatever its provinces' sizes.
import { Delaunay } from "d3-delaunay";

export type Point = [number, number];
export type Random = () => number;

const CELL = 15; // px between cells: the raggedness of the borders
const STRETCH = 1.24; // provinces are wider than tall, as the map and its labels are

export interface Grown {
  ownerAt: (x: number, y: number) => number; // the province's index, -1 for the sea
  provinces: Point[][]; // each province's border
  coast: (keep: (province: number) => boolean) => Point[]; // the border around some provinces
  box: { x0: number; y0: number; x1: number; y1: number };
}

// A generator with a fixed start for each text (xmur3 into mulberry32), so the same data
// always gives the same map.
export function randomFrom(seed: string): Random {
  let h = 1779033703 ^ seed.length;
  for (let i = 0; i < seed.length; i++) {
    h = Math.imul(h ^ seed.charCodeAt(i), 3432918353);
    h = (h << 13) | (h >>> 19);
  }
  return () => {
    h = (h + 0x6d2b79f5) | 0;
    let t = Math.imul(h ^ (h >>> 15), 1 | h);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const apart = (a: Point, b: Point): number => Math.hypot((a[0] - b[0]) / STRETCH, (a[1] - b[1]) * STRETCH);

// Where each province is centred: the first at 0,0, each next one against one before it, near
// the middle and clear of the others.
function centres(radii: number[], halfWidth: number, random: Random): Point[] {
  const placed: Point[] = [[0, 0]];
  for (let i = 1; i < radii.length; i++) {
    let best: Point = [0, 0];
    let least = Infinity;
    const turn = random() * Math.PI;
    for (let j = 0; j < i; j++) {
      for (let k = 0; k < 36; k++) {
        const angle = turn + (k * Math.PI) / 18;
        const reach = (radii[j] + radii[i]) * 0.86;
        const at: Point = [placed[j][0] + Math.cos(angle) * reach * STRETCH, placed[j][1] + (Math.sin(angle) * reach) / STRETCH];
        const crowded = placed.reduce((sum, p, n) => (n === j ? sum : sum + Math.max(0, radii[n] + radii[i] - apart(p, at))), 0);
        const outside = Math.max(0, Math.abs(at[0]) + radii[i] * STRETCH - halfWidth);
        const cost = crowded * 6 + outside * 12 + Math.hypot(at[0] * 0.7, at[1] * 1.6) + random() * 12;
        if (cost < least) {
          least = cost;
          best = at;
        }
      }
    }
    placed.push(best);
  }
  return placed;
}

export function growContinent(areas: number[], maxWidth: number, random: Random): Grown {
  const radii = areas.map((a) => Math.sqrt(a / Math.PI));
  const at = centres(radii, maxWidth / 2, random);
  const span = (axis: 0 | 1, scale: number) => Math.max(...at.map((c, i) => Math.abs(c[axis]) + radii[i] * scale)) * 1.25 + CELL * 4;
  const halfW = Math.min(maxWidth / 2, span(0, STRETCH));
  const halfH = span(1, 1 / STRETCH) + (span(0, STRETCH) - halfW) * 1.5; // what the width can't hold goes below
  const cols = Math.ceil((2 * halfW) / CELL);
  const rowsN = Math.ceil((2 * halfH) / CELL);
  const points: Point[] = [];
  for (let r = 0; r < rowsN; r++) {
    for (let c = 0; c < cols; c++) {
      points.push([-halfW + (c + 0.5 + (random() - 0.5) * 0.8) * CELL, -halfH + (r + 0.5 + (random() - 0.5) * 0.8) * CELL]);
    }
  }
  const delaunay = Delaunay.from(points);
  const edge = (i: number) => {
    const c = i % cols;
    const r = Math.floor(i / cols);
    return c < 2 || r < 2 || c >= cols - 2 || r >= rowsN - 2;
  };
  const near: number[][] = points.map((_, i) => [...delaunay.neighbors(i)]);
  const owner = new Int32Array(points.length).fill(-1);

  areas.forEach((area, p) => {
    const phase = [random() * 6.3, random() * 6.3];
    const rough = points.map(() => random() - 0.5);
    const cost = (i: number) => {
      const angle = Math.atan2(points[i][1] - at[p][1], points[i][0] - at[p][0]);
      return apart(points[i], at[p]) * (1 + 0.08 * Math.sin(3 * angle + phase[0]) + 0.06 * Math.sin(7 * angle + phase[1]) + 0.1 * rough[i]);
    };
    const open = new Map<number, number>();
    const offer = (i: number) => {
      if (owner[i] === -1 && !edge(i) && !open.has(i)) open.set(i, cost(i));
    };
    const cheapest = () => {
      let found = -1;
      let least = Infinity;
      for (const [i, c] of open) if (c < least) [found, least] = [i, c];
      return found;
    };
    if (p === 0) offer(delaunay.find(0, 0));
    else points.forEach((_, i) => owner[i] !== -1 && near[i].forEach(offer));
    let start = true;
    for (let left = Math.max(4, Math.round(area / (CELL * CELL))); left > 0; left--) {
      const i = cheapest();
      if (i === -1) break;
      if (start) open.clear(); // from here on it only grows from itself
      else open.delete(i);
      start = false;
      owner[i] = p;
      near[i].forEach(offer);
    }
  });

  // Smooth the coast: a cell held by one neighbour goes, a bay mostly shut in fills. Neither can
  // cut a province in two.
  const size = areas.map((_, p) => owner.reduce((n, o) => n + Number(o === p), 0));
  for (let pass = 0; pass < 4; pass++) {
    for (let i = 0; i < points.length; i++) {
      const around = near[i].map((n) => owner[n]);
      if (owner[i] !== -1) {
        if (around.filter((o) => o === owner[i]).length <= 1 && size[owner[i]] > 4) {
          size[owner[i]]--;
          owner[i] = -1;
        }
      } else if (!edge(i) && around.filter((o) => o !== -1).length >= near[i].length * 0.6) {
        const land = around.filter((o) => o !== -1);
        owner[i] = land.reduce((a, b) => (land.filter((o) => o === b).length > land.filter((o) => o === a).length ? b : a));
      }
    }
  }

  // Sea enclosed by land becomes land.
  const sea = new Set<number>();
  const queue = points.flatMap((_, i) => (edge(i) ? [i] : []));
  while (queue.length) {
    const i = queue.pop()!;
    if (sea.has(i) || owner[i] !== -1) continue;
    sea.add(i);
    queue.push(...near[i]);
  }
  for (let again = true; again; ) {
    again = false;
    for (let i = 0; i < points.length; i++) {
      if (owner[i] !== -1 || sea.has(i)) continue;
      const from = near[i].find((n) => owner[n] !== -1);
      if (from !== undefined) {
        owner[i] = owner[from];
        again = true;
      }
    }
  }

  // A border runs along the Voronoi edges between a cell inside and one outside. Its corners are
  // the triangles' centres, so the pieces join by triangle number, with no rounding. The longest
  // ring is the outline.
  const { triangles, halfedges } = delaunay;
  const corners = delaunay.voronoi([-halfW, -halfH, halfW, halfH]).circumcenters;
  const outline = (inside: (cell: number) => boolean): Point[] => {
    const next = new Map<number, number>();
    for (let e = 0; e < halfedges.length; e++) {
      const o = halfedges[e];
      if (o !== -1 && inside(triangles[e]) && !inside(triangles[o])) next.set(Math.floor(e / 3), Math.floor(o / 3));
    }
    let longest: number[] = [];
    while (next.size) {
      const ring: number[] = [];
      let t: number | undefined = next.keys().next().value;
      while (t !== undefined && next.has(t)) {
        ring.push(t);
        const to: number = next.get(t)!;
        next.delete(t);
        t = to;
      }
      if (ring.length > longest.length) longest = ring;
    }
    return longest.map((t) => [corners[2 * t], corners[2 * t + 1]]);
  };

  const land = points.filter((_, i) => owner[i] !== -1);
  const xs = land.map((p) => p[0]);
  const ys = land.map((p) => p[1]);
  let hint = 0;
  return {
    ownerAt: (x, y) => {
      if (Math.abs(x) > halfW || Math.abs(y) > halfH) return -1;
      hint = delaunay.find(x, y, hint);
      return owner[hint];
    },
    provinces: areas.map((_, p) => outline((i) => owner[i] === p)),
    coast: (keep) => outline((i) => owner[i] !== -1 && keep(owner[i])),
    box: { x0: Math.min(...xs) - CELL, y0: Math.min(...ys) - CELL, x1: Math.max(...xs) + CELL, y1: Math.max(...ys) + CELL },
  };
}
