// The territory map's layout: from plain data to shapes and positions, with no DOM. Continents
// are grown one by one (grow.ts), packed around the first, then filled: the capital,
// lines and their dots, names, the other dots, each in a place that overlaps nothing before it. A province
// where something doesn't fit is made larger and the layout runs again. A dot has no title on
// the map: it shows on hover or focus.
import { type Grown, growContinent, type Point, randomFrom } from "./grow";
import { nearer } from "./nearer";
import type { Links } from "./noteLinks";
import { textWidth, twoLines } from "./text";

export interface Continent {
  id: string;
  name: string;
  count?: number;
  unit?: string; // what it counts, for screen readers; default: note
  muted?: boolean; // grey, with a dashed border, and not a button
  hint?: string; // its tooltip
}

export interface Province {
  id: string;
  continent: string;
  name: string | null; // null when the continent isn't divided
  count?: number;
  unit?: string;
  muted?: boolean;
  hint?: string;
  weight?: number; // more room than its dots need, in dots
}

export interface Dot {
  id: string;
  province: string;
  title: string; // shown on hover or focus, and the accessible name
  label: string | null; // the note type, for its colour
  href: string;
  radius?: number; // its size in pixels, its ring included; default: the usual one
}

export type End = { dot: string } | { province: string } | { continent: string } | "capital";

export interface Line {
  id: string;
  from: End;
  to: End;
  kind: "solid" | "dashed";
  label?: string; // written along the line; for a straight line from the capital to a dot
  arrow?: "to" | "from" | "both"; // the ends with an arrowhead
  marker?: number; // a number in a round button on the line
  name?: string; // the marker's accessible name
}

export interface TerritoryData {
  continents: Continent[]; // the first is in the middle; muted ones last
  provinces: Province[];
  dots: Dot[];
  lines: Line[];
  capital: { province: string; title: string } | null;
  links?: Links; // between the notes: with them, linked ones are put nearer; not with lines to dots
  seed: string;
}

export interface Box { x: number; y: number; w: number; h: number }
export interface Text { lines: string[]; box: Box }
export interface LineLabel { text: string; x: number; y: number; w: number; angle: number; hidden: boolean } // its middle; angle in degrees, clockwise; hidden: too close to another line or name, so shown on hover only

export interface TerritoryLayout {
  width: number;
  height: number;
  continents: { id: string; coast: Point[]; litCoast: Point[]; name: Text }[]; // litCoast: without its muted provinces
  provinces: { id: string; border: Point[]; name: Text | null }[];
  dots: { id: string; x: number; y: number }[];
  lines: { id: string; points: Point[]; label: LineLabel | null; marker: Point | null }[];
  capital: { x: number; y: number; text: Text } | null;
}

export const MAP_WIDTH = 1080; // the narrowest the map is drawn; wider, its text keeps its size
const BIN = 12;
const PAD = 1; // bins of sea at the map's edges
const SEA = 2; // bins of sea between continents
const ATTEMPTS = 14;
const GROW = 1.22;
const NEAR = 8; // how far a line between continents keeps off the others
const SHAPES = 4; // how many sets of shapes are tried on a map with no capital
const LABEL_ATTEMPTS = 5; // how many times a province is made larger only to show every line's label
const DOT = 18;
const NAME_LINE = 18;
const CONTINENT_LINE = 26;
const MARKER = 30;

const PROVINCE_NAME = 14; // font sizes, as in styles.css
const CONTINENT_NAME = 20;
const MUTED_NAME = 13;
const RELATION = 12;
const LABEL_GAP = 10; // the least space between two lines' labels, else the later one is hidden

export const CAPITAL_END = 20; // where a line's visible part starts and stops, from the middle of its ends
export const DOT_END = 9;
export const ARROW = 9;

const around = (x: number, y: number, w: number, h = w): Box => ({ x: x - w / 2, y: y - h / 2, w, h });
const overlap = (a: Box, b: Box, gap = 0) =>
  a.x < b.x + b.w + gap && b.x < a.x + a.w + gap && a.y < b.y + b.h + gap && b.y < a.y + a.h + gap;

// Whether the segment passes through the box (Liang-Barsky).
export function crosses(a: Point, b: Point, box: Box): boolean {
  let from = 0;
  let to = 1;
  const d = [b[0] - a[0], b[1] - a[1]];
  const low = [box.x, box.y];
  const high = [box.x + box.w, box.y + box.h];
  for (const i of [0, 1]) {
    if (d[i] === 0) {
      if (a[i] < low[i] || a[i] > high[i]) return false;
      continue;
    }
    const t1 = (low[i] - a[i]) / d[i];
    const t2 = (high[i] - a[i]) / d[i];
    from = Math.max(from, Math.min(t1, t2));
    to = Math.min(to, Math.max(t1, t2));
  }
  return from <= to;
}

// A turned label as small upright boxes along it, which is what everything else is kept off.
export function labelBoxes({ x, y, w, angle }: Omit<LineLabel, "hidden">): Box[] {
  const size = 14;
  const n = Math.ceil(w / 8);
  const [dx, dy] = [Math.cos((angle * Math.PI) / 180), Math.sin((angle * Math.PI) / 180)];
  return Array.from({ length: n + 1 }, (_, i) => {
    const d = (i / n - 0.5) * (w - size);
    return around(x + dx * d, y + dy * d, size);
  });
}

export const lineCrosses = (points: Point[], box: Box) => points.some((p, i) => i > 0 && crosses(points[i - 1], p, box));

function curve(a: Point, b: Point, bend: number): Point[] {
  if (!bend) return [a, b];
  const c: Point = [(a[0] + b[0]) / 2 - (b[1] - a[1]) * bend, (a[1] + b[1]) / 2 + (b[0] - a[0]) * bend];
  return Array.from({ length: 19 }, (_, i) => {
    const t = i / 18;
    return [0, 1].map((k) => (1 - t) ** 2 * a[k] + 2 * t * (1 - t) * c[k] + t * t * b[k]) as Point;
  });
}

function nameSize(name: string, count: number | undefined, size: number, line: number, chars: number) {
  const lines = twoLines(name, chars);
  const tail = count === undefined ? 0 : textWidth(` ${count}`, size);
  const widths = lines.map((l, i) => textWidth(l, size, true) + (i === lines.length - 1 ? tail : 0));
  return { lines, w: Math.max(...widths) + 4, h: lines.length * line };
}

const provinceName = (p: Pick<Province, "name" | "count">) => nameSize(p.name ?? "", p.count, PROVINCE_NAME, NAME_LINE, 22);
const continentName = (c: Continent) =>
  c.muted ? nameSize(c.name, undefined, MUTED_NAME, NAME_LINE, 20) : nameSize(c.name, c.count, CONTINENT_NAME, CONTINENT_LINE, 26);

// Room for a province's name and dots, with the space placing them loosely takes.
function areaOf(p: Province, name: string | null, dots: Dot[], capital: string | null): number {
  const size = name === null ? null : provinceName({ name, count: p.count });
  const room = dots.length * 2100 + (size ? size.w * size.h * 2 : 0) + (capital ? 16000 : 0) + (p.weight ?? 0) * 900;
  const widest = Math.max(size?.w ?? 0, 60);
  return Math.max(room, (Math.PI / 4) * (widest + 36) ** 2 * (p.muted ? 0.55 : 0.66));
}

interface Placed { shape: Grown; dx: number; dy: number; name: Box; lines: string[] }

// The continents side by side: the first in the middle, each next one as near to it as it fits.
function packFrom(shapes: Omit<Placed, "dx" | "dy">[], side: number): { placed: Placed[]; height: number } {
  const cols = MAP_WIDTH / BIN;
  const bins = shapes.map(({ shape: { box, ownerAt }, name }) => {
    const x0 = Math.floor(Math.min(box.x0, name.x) / BIN);
    const x1 = Math.ceil(Math.max(box.x1, name.x + name.w) / BIN);
    const y0 = Math.floor(Math.min(box.y0, name.y) / BIN);
    const y1 = Math.ceil(Math.max(box.y1, name.y + name.h) / BIN);
    const cells: Point[] = [];
    for (let r = y0; r < y1; r++) {
      for (let c = x0; c < x1; c++) {
        const bin = { x: c * BIN, y: r * BIN, w: BIN, h: BIN };
        if (ownerAt(bin.x + BIN / 2, bin.y + BIN / 2) !== -1 || overlap(bin, name)) cells.push([c, r]);
      }
    }
    const cs = cells.map((c) => c[0]);
    const rs = cells.map((c) => c[1]);
    return { cells, left: Math.min(...cs), right: Math.max(...cs), top: Math.min(...rs), bottom: Math.max(...rs) };
  });
  // Taken bins, on a grid tall enough for every continent on top of the others, both ways.
  const tall = bins.reduce((sum, b) => sum + b.bottom - b.top + 1 + 2 * SEA, 0) + 2 * SEA;
  const wide = cols + 2 * SEA;
  const taken = new Uint8Array(wide * 2 * tall);
  const key = (c: number, r: number) => (r + tall) * wide + c + SEA;
  let high = 0;
  let low = 0;
  const at = bins.map((b, i): Point => {
    const middle: Point = [(b.left + b.right + 1) / 2, (b.top + b.bottom + 1) / 2];
    const spots: { at: Point; far: number }[] = [];
    if (i === 0) spots.push({ at: [Math.round(cols / 2 - middle[0] + side * (cols / 2 - PAD - (b.right - b.left + 1) / 2 - 1)), Math.round(-middle[1])], far: 0 });
    else {
      for (let c = PAD - b.left; c <= cols - PAD - 1 - b.right; c++) {
        for (let r = high - b.bottom - SEA - 1; r <= low - b.top + SEA + 1; r++) {
          const taller = Math.max(0, high - b.top - r) + Math.max(0, b.bottom + r - low);
          spots.push({ at: [c, r], far: taller * 2 + Math.hypot(c + middle[0] - cols / 2, (r + middle[1]) * 1.3) * 0.5 });
        }
      }
      spots.sort((x, y) => x.far - y.far);
    }
    const spot = spots.find((s) => b.cells.every(([c, r]) => !taken[key(c + s.at[0], r + s.at[1])]))?.at ?? [0, 0];
    for (const [c, r] of b.cells) {
      for (let y = -SEA; y <= SEA; y++) for (let x = -SEA; x <= SEA; x++) taken[key(c + spot[0] + x, r + spot[1] + y)] = 1;
    }
    high = i ? Math.min(high, b.top + spot[1]) : b.top + spot[1];
    low = i ? Math.max(low, b.bottom + spot[1]) : b.bottom + spot[1];
    return spot;
  });
  const left = Math.min(...bins.map((b, i) => b.left + at[i][0]));
  const right = cols - 1 - Math.max(...bins.map((b, i) => b.right + at[i][0]));
  const shift = Math.trunc((right - left) / 2);
  const top = Math.min(...bins.map((b, i) => b.top + at[i][1])) - PAD;
  const bottom = Math.max(...bins.map((b, i) => b.bottom + at[i][1])) + 1 + PAD;
  return {
    placed: shapes.map((s, i) => {
      const dx = (at[i][0] + shift) * BIN;
      const dy = (at[i][1] - top) * BIN;
      return { ...s, dx, dy, name: { ...s.name, x: s.name.x + dx, y: s.name.y + dy } };
    }),
    height: (bottom - top) * BIN,
  };
}

// The first continent in the middle, or to a side when that makes a shorter map.
function pack(shapes: Omit<Placed, "dx" | "dy">[]) {
  const tried = (shapes.length > 1 ? [0, -1, 1] : [0]).map((side) => packFrom(shapes, side));
  return tried.reduce((a, b) => (b.height < a.height - 40 ? b : a));
}

const every = <T,>(list: T[], most: number): T[] => {
  const step = Math.max(1, Math.ceil(list.length / most));
  return list.filter((_, i) => i % step === 0);
};

type Shape = Omit<Placed, "dx" | "dy"> & { coast: Point[] };

function attempt(data: TerritoryData, scale: Map<string, number>, grown: Map<string, Shape>, showLabels: boolean): { layout: TerritoryLayout; crowded: Set<string> } {
  const { continents, provinces, dots, lines, capital, seed } = data;
  const crowded = new Set<string>();
  const inside = continents.map((c) => {
    const mine = provinces.filter((p) => p.continent === c.id);
    // The capital's province first, in the middle; then the others, muted ones on the outside.
    const rank = (p: Province) => (p.id === capital?.province ? 0 : p.muted ? 2 : 1);
    return mine.sort((a, b) => rank(a) - rank(b));
  });
  const dotsIn = new Map(provinces.map((p) => [p.id, dots.filter((d) => d.province === p.id)]));

  const shapes = continents.map((c, i) => {
    // A muted continent has its name inside; any other above its north coast.
    const areas = inside[i].map((p) => areaOf(p, c.muted ? c.name : p.name, dotsIn.get(p.id)!, capital?.province === p.id ? capital.title : null) * (scale.get(p.id) ?? 1));
    const key = `${c.id}|${areas.join()}`;
    const before = grown.get(key);
    if (before) return before; // unchanged since the last attempt
    const shape = growContinent(areas, i === 0 && continents.length > 1 ? MAP_WIDTH * 0.62 : MAP_WIDTH - 4 * BIN, randomFrom(`${seed}|${c.id}`));
    const { lines: text, w, h } = continentName(c);
    const x = (shape.box.x0 + shape.box.x1) / 2;
    const coast = shape.coast(() => true);
    const top = Math.min(...coast.filter((p) => Math.abs(p[0] - x) < w / 2 + 8).map((p) => p[1]));
    const made = { shape, coast, lines: text, name: c.muted ? { x, y: 0, w: 0, h: 0 } : { x: x - w / 2, y: top - h - 6, w, h } };
    grown.set(key, made);
    return made;
  });
  const { placed, height } = pack(shapes);

  // Which province a point is in, on a grid fine enough for text.
  const GRID = 6;
  const gridCols = Math.ceil(MAP_WIDTH / GRID);
  const gridRows = Math.ceil(height / GRID);
  const index = new Map(provinces.map((p, i) => [p.id, i]));
  const owner = new Int16Array(gridCols * gridRows).fill(-1);
  placed.forEach(({ shape, dx, dy }, i) => {
    const { x0, y0, x1, y1 } = shape.box;
    for (let r = Math.max(0, Math.floor((y0 + dy) / GRID)); r < Math.min(gridRows, (y1 + dy) / GRID); r++) {
      for (let c = Math.max(0, Math.floor((x0 + dx) / GRID)); c < Math.min(gridCols, (x1 + dx) / GRID); c++) {
        const p = shape.ownerAt((c + 0.5) * GRID - dx, (r + 0.5) * GRID - dy);
        if (p !== -1) owner[r * gridCols + c] = index.get(inside[i][p].id)!;
      }
    }
  });
  const at = (x: number, y: number) =>
    x < 0 || y < 0 || x >= MAP_WIDTH || y >= height ? -1 : owner[Math.floor(y / GRID) * gridCols + Math.floor(x / GRID)];
  const within = (b: Box, p: number) => {
    for (let y = b.y; ; y = Math.min(y + GRID, b.y + b.h)) {
      for (let x = b.x; ; x = Math.min(x + GRID, b.x + b.w)) {
        if (at(x, y) !== p) return false;
        if (x >= b.x + b.w) break;
      }
      if (y >= b.y + b.h) return true;
    }
  };
  const spots: Point[][] = provinces.map(() => []);
  for (let r = 0; r < gridRows; r += 2) {
    for (let c = 0; c < gridCols; c += 2) {
      const p = owner[r * gridCols + c];
      if (p !== -1) spots[p].push([(c + 0.5) * GRID, (r + 0.5) * GRID]);
    }
  }
  const middle = (p: number): Point => {
    const s = spots[p];
    return [s.reduce((n, q) => n + q[0], 0) / s.length, s.reduce((n, q) => n + q[1], 0) / s.length];
  };

  // What is placed so far. A box is free when it meets none of it.
  const boxes: Box[] = placed.filter((_, i) => !continents[i].muted).map((p) => p.name);
  const drawn: Point[][] = [];
  const free = (b: Box, gap = 3) => !boxes.some((o) => overlap(b, o, gap)) && !drawn.some((l) => lineCrosses(l, b));

  // The capital, at the point of its province that is deepest inside.
  let capitalAt: Point | null = null;
  let capitalText: Text | null = null;
  let capitalBox: Box | null = null; // the one box a line from the capital may leave through
  if (capital) {
    const p = index.get(capital.province)!;
    const w = textWidth(capital.title, PROVINCE_NAME, true) + 4;
    const m = middle(p);
    const depth = ([x, y]: Point) => {
      let d = 0;
      while (d < 200 && [0, 1, 2, 3, 4, 5, 6, 7].every((k) => at(x + Math.cos((k * Math.PI) / 4) * d, y + Math.sin((k * Math.PI) / 4) * d) === p)) d += 12;
      return d;
    };
    const best = spots[p].reduce(
      (a, s) => {
        const score = depth(s) - Math.hypot(s[0] - m[0], s[1] - m[1]) * 0.4;
        return score > a.score ? { s, score } : a;
      },
      { s: m, score: -Infinity },
    ).s;
    capitalAt = best;
    capitalText = { lines: [capital.title], box: { x: best[0] - w / 2, y: best[1] + 20, w, h: NAME_LINE } };
    capitalBox = around(best[0], best[1], 38);
    boxes.push(capitalBox, capitalText.box);
  }

  // Province names near the top, muted ones in the middle.
  const names = new Map<string, Text>();
  const placeName = (p: Province, name: { lines: string[]; w: number; h: number }) => {
    const i = index.get(p.id)!;
    const m = middle(i);
    const muted = !!p.muted;
    const options = spots[i]
      .map(([x, y]) => ({ box: around(x, y, name.w, name.h), score: Math.abs(x - m[0]) * (muted ? 1 : 0.5) + (muted ? Math.abs(y - m[1]) : y - m[1]) }))
      .sort((a, b) => a.score - b.score);
    const roomy = (b: Box) => ({ x: b.x - 6, y: b.y - 4, w: b.w + 12, h: b.h + 8 });
    let found = options.find((o) => within(roomy(o.box), i) && free(o.box));
    if (!found) {
      crowded.add(p.id);
      found = options.find((o) => free(o.box)) ?? { box: around(m[0], m[1], name.w, name.h), score: 0 };
    }
    names.set(p.id, { lines: name.lines, box: found.box });
    boxes.push(found.box);
  };
  const placedDots = new Map<string, TerritoryLayout["dots"][number]>();
  const put = (d: Dot, x: number, y: number) => {
    placedDots.set(d.id, { id: d.id, x, y });
    boxes.push(around(x, y, DOT));
  };

  const layoutLines = new Map<string, TerritoryLayout["lines"][number]>();
  const labels: Box[] = [];
  // A line's label, on the line, in the middle of the part between its two ends.
  const labelOn = (points: Point[], text: string): LineLabel => {
    const [a, b] = [points[0], points[points.length - 1]];
    const length = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
    const t = (CAPITAL_END + length - DOT_END) / 2 / length;
    const angle = (Math.atan2(b[1] - a[1], b[0] - a[0]) * 180) / Math.PI;
    // Never upside down: a line to the left is read from its far end.
    const upright = angle > 90 ? angle - 180 : angle <= -90 ? angle + 180 : angle;
    const label = { text, x: a[0] + (b[0] - a[0]) * t, y: a[1] + (b[1] - a[1]) * t, w: textWidth(text, RELATION) + 4, angle: upright };
    return { ...label, hidden: !labelBoxes(label).every((box) => free(box) && !labels.some((o) => overlap(box, o, LABEL_GAP))) };
  };

  // Lines from the capital to a dot, placed with their dot: near the capital, spread around it.
  const toDot = lines.flatMap((l) => (l.from === "capital" && typeof l.to === "object" && "dot" in l.to ? [{ line: l, dot: dots.find((d) => d.id === (l.to as { dot: string }).dot)! }] : []));
  const angles: number[] = [];
  const turned = (a: number, b: number) => Math.abs(Math.atan2(Math.sin(a - b), Math.cos(a - b)));
  const spread = Math.min(0.9, (Math.PI * 1.6) / Math.max(1, toDot.length));
  if (capitalAt) {
    const from = capitalAt;
    // Further out with many relations, and in a province made larger because they didn't fit.
    const reach = (110 + 9 * toDot.length) * Math.sqrt(scale.get(capital!.province) ?? 1);
    for (const { line, dot } of toDot) {
      // Long enough for its label, with some line and an arrowhead on each side of it.
      const least = line.label ? CAPITAL_END + DOT_END + 2 * (ARROW + 10) + textWidth(line.label, RELATION) + 4 : 70;
      const p = index.get(dot.province)!;
      const own = dot.province === capital!.province;
      const options = spots[p]
        .map(([x, y]) => {
          const far = Math.hypot(x - from[0], y - from[1]);
          const angle = Math.atan2(y - from[1], x - from[0]);
          const close = angles.reduce((sum, a) => sum + Math.max(0, spread - turned(a, angle)), 0);
          return { x, y, angle, far, score: Math.abs(far - (own ? Math.max(reach, least + 8) : 0)) * (own ? 1 : 0.5) + close * 260 };
        })
        .filter((o) => o.far > least && within(around(o.x, o.y, DOT + 6), p) && free(around(o.x, o.y, DOT + 4)))
        .sort((a, b) => a.score - b.score);
      let done = false;
      // Where the label fits if there is such a place, else anywhere the line does.
      for (const [o, hide] of [false, true].flatMap((h) => options.map((x) => [x, h] as const))) {
        const points: Point[] = [from, [o.x, o.y]];
        const start: Point = [from[0] + Math.cos(o.angle) * 28, from[1] + Math.sin(o.angle) * 28];
        if (boxes.some((b) => b !== capitalBox && crosses(from, [o.x, o.y], { x: b.x - 2, y: b.y - 2, w: b.w + 4, h: b.h + 4 }))) continue;
        const label = line.label ? labelOn(points, line.label) : null;
        if (label?.hidden && !hide) continue;
        if (label?.hidden && showLabels) crowded.add(dot.province).add(capital!.province);
        put(dot, o.x, o.y);
        if (label && !label.hidden) {
          boxes.push(...labelBoxes(label));
          labels.push(...labelBoxes(label));
        }
        drawn.push([start, [o.x, o.y]]);
        angles.push(o.angle);
        layoutLines.set(line.id, { id: line.id, points, label, marker: null });
        done = true;
        break;
      }
      if (!done) {
        crowded.add(dot.province).add(capital!.province);
        const o = options[0] ?? { x: middle(p)[0], y: middle(p)[1] };
        const points: Point[] = [from, [o.x, o.y]];
        const label = line.label ? labelOn(points, line.label) : null;
        put(dot, o.x, o.y);
        if (label && !label.hidden) {
          boxes.push(...labelBoxes(label));
          labels.push(...labelBoxes(label));
        }
        drawn.push(points);
        layoutLines.set(line.id, { id: line.id, points, label, marker: null });
      }
    }
  }

  // The other lines: a slight curve between the two ends, whichever way crosses least.
  const coasts = placed.map(({ dx, dy }, i) => shapes[i].coast.map(([x, y]): Point => [x + dx, y + dy]));
  const continentOf = (x: number, y: number) => {
    const p = at(x, y);
    return p === -1 ? null : provinces[p].continent;
  };
  const endPoints = (e: End, most: number): { points: Point[]; continent: string | null } => {
    if (e === "capital") return { points: capitalAt ? [capitalAt] : [], continent: null };
    if ("dot" in e) {
      const d = placedDots.get(e.dot);
      return { points: d ? [[d.x, d.y]] : [], continent: null };
    }
    if ("province" in e) return { points: [middle(index.get(e.province)!)], continent: null };
    return { points: every(coasts[continents.findIndex((c) => c.id === e.continent)], most), continent: e.continent };
  };
  const straight = (l: Line) => !layoutLines.has(l.id) && typeof l.to === "object" && "dot" in l.to;
  for (const line of lines.filter((l) => !layoutLines.has(l.id) && !straight(l))) {
    const a = endPoints(line.from, 24);
    const b = endPoints(line.to, a.points.length > 1 ? 24 : 70);
    const fromCapital = line.from === "capital" ? capitalAt : null;
    const start = fromCapital ? continentOf(...fromCapital) : a.continent;
    const goal = b.continent;
    let best: { points: Point[]; marker: Point | null; cost: number; bad: boolean; strays: number } | null = null;
    // Between two continents a straight line. On a map of notes, whose continents are few, it bends
    // when a straight one meets something, and keeps a little off the coasts it passes.
    const coastal = a.points.length > 1;
    const careful = coastal && !capital && dots.length > 0;
    const near = careful ? [[0, 0], [NEAR, 0], [-NEAR, 0], [0, NEAR], [0, -NEAR]] : [[0, 0]];
    for (const bends of careful ? [[0], [0.15, -0.15, 0.3, -0.3, 0.5, -0.5]] : coastal ? [[0]] : [[0, 0.1, -0.1, 0.2, -0.2, 0.32, -0.32]]) {
      if (best && !best.bad && !best.strays) break;
      for (const [p, q] of a.points.flatMap((p) => b.points.map((q) => [p, q] as const))) {
        const length = Math.hypot(p[0] - q[0], p[1] - q[1]);
        if (best && length > best.cost) continue;
        for (const bend of bends) {
          const points = curve(p, q, bend);
          const samples = points.length > 2 ? points : Array.from({ length: 19 }, (_, i): Point => [p[0] + ((q[0] - p[0]) * i) / 18, p[1] + ((q[1] - p[1]) * i) / 18]);
          const marker = line.marker === undefined ? null : coastal ? samples[9] : q;
          const hits = boxes.filter((o) => !(fromCapital && o === capitalBox) && lineCrosses(samples, { x: o.x - 2, y: o.y - 2, w: o.w + 4, h: o.h + 4 })).length;
          const box = marker ? around(marker[0], marker[1], MARKER) : null;
          const covered = box && (!free(box) || box.x < 0 || box.y < 0 || box.x + box.w > MAP_WIDTH || box.y + box.h > height) ? 1 : 0;
          const strays = samples.filter((s) => near.some(([x, y]) => {
            const c = continentOf(s[0] + x, s[1] + y);
            return c !== null && c !== start && c !== goal;
          })).length;
          const inGoal = samples.slice(0, -2).filter((s) => continentOf(s[0], s[1]) === goal).length;
          const cost = length + Math.abs(bend) * 60 + (fromCapital ? angles.reduce((n, g) => n + Math.max(0, 0.35 - turned(g, Math.atan2(samples[4][1] - p[1], samples[4][0] - p[0]))), 0) * 300 : 0) + (hits + covered) * 2000 + strays * (careful ? 400 : 60) + inGoal * 40;
          if (!best || cost < best.cost) best = { points: samples, marker, cost, bad: hits + covered > 0, strays };
        }
      }
    }
    if (!best) continue;
    if (best.bad && capital) crowded.add(capital.province);
    // Without a capital the line has no other way: more room at its far end moves the continents.
    if (careful && (best.bad || best.strays)) for (const p of provinces) if (p.continent === goal) crowded.add(p.id);
    drawn.push(best.points);
    if (best.marker) boxes.push(around(best.marker[0], best.marker[1], MARKER));
    layoutLines.set(line.id, { id: line.id, points: best.points, label: null, marker: best.marker });
  }

  // Names go in once the lines are drawn: they have more places to choose from.
  continents.forEach((c, i) => {
    if (c.muted) placeName({ ...inside[i][0], muted: true }, continentName(c));
    else for (const p of inside[i]) if (p.name !== null) placeName(p, provinceName(p));
  });

  // The remaining dots, each where it is clear of the others.
  const random = randomFrom(`${seed}|dots`);
  const rest = dots.filter((d) => !placedDots.has(d.id));
  for (const d of rest) {
    const p = index.get(d.province)!;
    const others = [...placedDots.values()];
    const options = spots[p]
      .map(([sx, sy]) => {
        const x = sx + (random() - 0.5) * 8;
        const y = sy + (random() - 0.5) * 8;
        const gap = others.reduce((least, o) => Math.min(least, Math.hypot(o.x - x, (o.y - y) * 1.6)), 75);
        return { x, y, score: gap + random() * 14 };
      })
      .filter((o) => within(around(o.x, o.y, DOT + 8), p) && free(around(o.x, o.y, DOT + 2)))
      .sort((a, b) => b.score - a.score);
    if (!options.length) crowded.add(d.province);
    const o = options[0] ?? { x: middle(p)[0], y: middle(p)[1] };
    put(d, o.x, o.y);
  }
  // Lines between two dots, or to one from elsewhere than the capital: straight, once both are placed.
  for (const line of lines.filter(straight)) {
    const [a] = endPoints(line.from, 1).points;
    const [b] = endPoints(line.to, 1).points;
    if (a && b) layoutLines.set(line.id, { id: line.id, points: [a, b], label: null, marker: null });
  }

  const moved = (ring: Point[], i: number) => ring.map(([x, y]): Point => [x + placed[i].dx, y + placed[i].dy]);
  return {
    crowded,
    layout: {
      width: MAP_WIDTH,
      height,
      continents: continents.map((c, i) => ({
        id: c.id,
        coast: coasts[i],
        litCoast: moved(placed[i].shape.coast((p) => !inside[i][p].muted), i),
        name: c.muted ? names.get(inside[i][0].id)! : { lines: placed[i].lines, box: placed[i].name },
      })),
      provinces: continents.flatMap((c, i) =>
        inside[i].map((p, k) => ({ id: p.id, border: moved(placed[i].shape.provinces[k], i), name: c.muted ? null : (names.get(p.id) ?? null) }))),
      dots: dots.map((d) => placedDots.get(d.id)!),
      lines: lines.flatMap((l) => layoutLines.get(l.id) ?? []),
      capital: capitalAt && capitalText ? { x: capitalAt[0], y: capitalAt[1], text: capitalText } : null,
    },
  };
}

function settle(data: TerritoryData): { layout: TerritoryLayout; fits: boolean } {
  const scale = new Map<string, number>();
  const grown = new Map<string, Shape>();
  for (let n = 1; ; n++) {
    const { layout, crowded } = attempt(data, scale, grown, n <= LABEL_ATTEMPTS);
    if (!crowded.size || n === ATTEMPTS) return { layout, fits: !crowded.size };
    for (const id of crowded) scale.set(id, (scale.get(id) ?? 1) * GROW);
  }
}

export const layoutTerritory = (data: TerritoryData): TerritoryLayout => nearer(data, placed(data));

function placed(data: TerritoryData): TerritoryLayout {
  const first = settle(data);
  if (first.fits || data.capital || !data.dots.length) return first.layout;
  // Lines between continents can be in each other's way however large those are: other shapes may not be.
  for (let n = 2; n <= SHAPES; n++) {
    const next = settle({ ...data, seed: `${data.seed}|${n}` });
    if (next.fits) return next.layout;
  }
  return first.layout;
}
