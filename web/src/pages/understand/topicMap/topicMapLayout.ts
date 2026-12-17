// The topic map's geometry and scales: pure functions of the API's data, so the same graph
// always gives the same picture and nothing has to be stored.
import { forceCollide, forceLink, forceManyBody, forceSimulation, forceX, forceY, type SimulationNodeDatum } from "d3-force";
import { packEnclose, packSiblings } from "d3-hierarchy";
import type { S } from "../../../api/client";

type MapTopic = S["MapTopic"];
type TopicEdge = S["TopicEdge"];

export const MIN_WIDTH = 900;
export const MIN_HEIGHT = 660;
export const RING = 6; // width of the ring of note types
const LABEL_GAP = 24; // room around a circle, for the name under it
const MAX_DENSITY = 0.4; // share of the canvas the circles may take before it grows
const TICKS = 300;
const STARTS = 40;

export interface Point {
  x: number;
  y: number;
}

export interface Layout {
  width: number;
  height: number;
  at: Map<string, Point>;
}

export const radius = (size: number) => 6 * Math.sqrt(size);

// Roughly, in the 12 px font of the names.
const labelWidth = (label: string) => label.length * 6.8;

export function linkedKeys(edges: TopicEdge[]): Set<string> {
  return new Set(edges.flatMap((e) => [e.a, e.b]));
}

interface Node extends SimulationNodeDatum {
  x: number;
  y: number;
  key: string;
  r: number;
  half: number; // half the width of the circle or its name, whichever is wider
}

interface Link {
  source: Node;
  target: Node;
  pairs: number;
}

// How far a point is from the line between two others.
function distance(p: Point, a: Point, b: Point): number {
  const [dx, dy] = [b.x - a.x, b.y - a.y];
  const t = Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / (dx * dx + dy * dy || 1)));
  return Math.hypot(p.x - a.x - t * dx, p.y - a.y - t * dy);
}

const side = (a: Point, b: Point, c: Point) => Math.sign((b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x));
const cross = (a: Point, b: Point, c: Point, d: Point) => side(a, b, c) !== side(a, b, d) && side(c, d, a) !== side(c, d, b);

// How hard a layout is to read: lines that run behind a circle they don't belong to, lines that
// cross, and names that run into each other.
export function clutter(nodes: Node[], links: Link[]): number {
  let cost = 0;
  links.forEach((l, i) => {
    for (const n of nodes) if (n !== l.source && n !== l.target && distance(n, l.source, l.target) < n.r) cost += 4;
    for (const m of links.slice(i + 1)) {
      const shared = l.source === m.source || l.source === m.target || l.target === m.source || l.target === m.target;
      if (!shared && cross(l.source, l.target, m.source, m.target)) cost += 1;
    }
  });
  nodes.forEach((a, i) => {
    for (const b of nodes.slice(i + 1)) {
      const apart = Math.abs(a.x - b.x) >= a.half + b.half || Math.abs(a.y + a.r - (b.y + b.r)) >= 14;
      if (!apart) cost += 3;
    }
  });
  return cost;
}

// Where each linked topic goes. They start in a spiral, largest first (the order they come in);
// links then pull topics together, harder with more pairs, and circles push apart. Where they end
// depends on where they start, so several fixed starts are tried and the clearest result is kept.
export function layoutTopics(topics: MapTopic[], edges: TopicEdge[]): Layout {
  const linked = linkedKeys(edges);
  const sizes = topics
    .filter((t) => linked.has(t.key))
    .map((t) => ({ key: t.key, r: radius(t.size), half: Math.max(radius(t.size), labelWidth(t.label) / 2) }));
  const area = sizes.reduce((sum, n) => sum + Math.PI * (n.r + LABEL_GAP) ** 2, 0);
  const grow = Math.max(1, Math.sqrt(area / (MAX_DENSITY * MIN_WIDTH * MIN_HEIGHT)));
  const width = Math.round(MIN_WIDTH * grow);
  const height = Math.round(MIN_HEIGHT * grow);

  const run = (start: number): { nodes: Node[]; links: Link[] } => {
    const nodes: Node[] = sizes.map((n, i) => {
      // The first start has the largest topic in the middle; the others turn and widen the spiral.
      const [angle, far] = [i * 2.4 + start * 1.7 * (i + 1), 60 * Math.sqrt(i + (start % 5) * 2)];
      return { ...n, x: far * Math.cos(angle), y: 0.7 * far * Math.sin(angle) };
    });
    const of = new Map(nodes.map((n) => [n.key, n]));
    const links: Link[] = edges.map((e) => ({ source: of.get(e.a)!, target: of.get(e.b)!, pairs: e.pairs }));
    const simulation = forceSimulation(nodes)
      .force("link", forceLink<Node, Link>(links).distance((l) => l.source.r + l.target.r + 70).strength((l) => Math.min(0.9, 0.08 * Math.sqrt(l.pairs))))
      .force("charge", forceManyBody().strength(-1400))
      .force("x", forceX(0).strength(0.05))
      .force("y", forceY(0).strength(0.09))
      .force("collide", forceCollide<Node>((n) => n.r + LABEL_GAP).strength(1).iterations(4))
      .stop();
    for (let i = 0; i < TICKS; i++) {
      simulation.tick();
      for (const n of nodes) {
        const [x, y] = [width / 2 - n.half - 10, height / 2 - n.r - 10];
        n.x = Math.max(-x, Math.min(x, n.x));
        n.y = Math.max(-y, Math.min(y - 20, n.y)); // 20 px for the name below
      }
    }
    return { nodes, links };
  };

  let best: Node[] = [];
  let least = Infinity;
  for (let start = 0; start < STARTS && least > 0; start++) {
    const { nodes, links } = run(start);
    const cost = clutter(nodes, links);
    if (cost < least) [best, least] = [nodes, cost];
  }
  return { width, height, at: new Map(best.map((n) => [n.key, { x: n.x + width / 2, y: n.y + height / 2 }])) };
}

const TRIM = 24;

// One topic with the topics it is linked to, and only its own edges.
export function around(map: S["TopicMap"], key: string): S["TopicMap"] {
  const edges = map.edges.filter((e) => e.a === key || e.b === key);
  const keys = linkedKeys(edges).add(key);
  return { ...map, edges, topics: map.topics.filter((t) => keys.has(t.key)) };
}

// The same places on a canvas only as high as they need.
export function trimmed(layout: Layout, topics: MapTopic[]): Layout {
  const placed = topics.filter((t) => layout.at.has(t.key)).map((t) => ({ y: layout.at.get(t.key)!.y, r: radius(t.size) }));
  if (!placed.length) return layout;
  const top = Math.min(...placed.map((t) => t.y - t.r)) - TRIM;
  const bottom = Math.max(...placed.map((t) => t.y + t.r)) + NAME + TRIM;
  return { ...layout, height: Math.round(bottom - top), at: new Map([...layout.at].map(([k, p]) => [k, { x: p.x, y: p.y - top }])) };
}

export const ZOOM_STEP = 1.25;
export const MIN_ZOOM = 0.5;
export const MAX_ZOOM = 4;

export function clampZoom(k: number): number {
  const z = Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, k));
  return Math.abs(z - 1) < 0.01 ? 1 : z;
}

export interface Size {
  width: number;
  height: number;
}

// The canvas at a zoom. It is never smaller than the `frame` it shows in, so there is room around a
// small map, and it holds `area`: the layout, or more once topics were moved out of it. The layout
// stays in the middle. Places and circles scale, names don't, so a map zoomed out keeps a margin for
// them. `to` and `from` turn a place on the map into one on the canvas and back.
export function scaled(layout: Layout, k: number, area: Size = layout, frame: Size = { width: 0, height: 0 }) {
  const less = Math.max(0, 1 - k);
  const width = Math.round(Math.max(frame.width, area.width * k, layout.width * k + less * 240));
  const height = Math.round(Math.max(frame.height, area.height * k, layout.height * k + less * 60));
  return {
    width,
    height,
    to: (p: Point): Point => ({ x: (p.x - layout.width / 2) * k + width / 2, y: (p.y - layout.height / 2) * k + height / 2 }),
    from: (p: Point): Point => ({ x: (p.x - width / 2) / k + layout.width / 2, y: (p.y - height / 2) / k + layout.height / 2 }),
  };
}

const NAME = 20; // room for the name under a circle, at any zoom

// A circle's place kept inside what the frame can show at this zoom, or inside `area` when that is
// larger; and the area that then holds it. The area only grows, evenly on both sides, so the map
// doesn't shift while a circle is dragged.
export function putInside(layout: Layout, k: number, area: Size, frame: Size, p: Point, r: number): { at: Point; area: Size } {
  const name = NAME / k;
  const [w, h] = [Math.max(area.width, frame.width / k) / 2, Math.max(area.height, frame.height / k) / 2];
  const dx = Math.max(r - w, Math.min(w - r, p.x - layout.width / 2));
  const dy = Math.max(r - h, Math.min(h - r - name, p.y - layout.height / 2));
  return {
    at: { x: dx + layout.width / 2, y: dy + layout.height / 2 },
    area: {
      width: Math.max(area.width, 2 * (Math.abs(dx) + r)),
      height: Math.max(area.height, 2 * Math.max(r - dy, dy + r + name)),
    },
  };
}

// The subtopics as circles packed inside a topic's ring, around (0, 0).
export function packSubtopics(subtopics: S["MapSubtopic"][], topicRadius: number) {
  const circles = packSiblings(subtopics.map((s) => ({ s, r: Math.sqrt(s.size) })));
  if (!circles.length) return [];
  const outer = packEnclose(circles);
  const k = (topicRadius - RING - 4) / outer.r;
  return circles.map((c) => ({ subtopic: c.s, x: (c.x - outer.x) * k, y: (c.y - outer.y) * k, r: Math.max(2, c.r * k - 1.5) }));
}

// The middle of the part of an edge that shows between its two circles.
export function middle(a: Point, ra: number, b: Point, rb: number): Point {
  const d = Math.hypot(b.x - a.x, b.y - a.y) || 1;
  const t = (ra + (d - rb)) / 2 / d;
  return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t };
}

export type Weight = "pairs" | "normalized";

export const strongest = (edges: TopicEdge[], weight: Weight) => Math.max(0, ...edges.map((e) => e[weight]));

// The step `value` is in: the number of `limits` it has reached.
const step = (value: number, limits: number[]) => limits.filter((l) => value >= l).length;

const WIDTHS = [1.25, 2, 2.5, 3, 3.5, 10];

// Line width: by the number of pairs, or by the share of the highest normalized value.
export function lineWidth(e: TopicEdge, weight: Weight, max: number): number {
  return WIDTHS[weight === "pairs" ? step(e.pairs, [2, 3, 4, 5, 20]) : step(e.normalized / (max || 1), [0.1, 0.2, 0.3, 0.4, 0.75])];
}

// The colour step of a matrix cell, 1 to 4.
export function colourStep(e: TopicEdge, weight: Weight, max: number): number {
  return 1 + (weight === "pairs" ? step(e.pairs, [2, 4, 20]) : step(e.normalized / (max || 1), [0.1, 0.25, 0.75]));
}

export type Order = "neighbours" | "size" | "az";

// How far the edges between these topics are from the diagonal: each by its pairs times the places
// between its two topics.
export function spread(keys: string[], edges: TopicEdge[]): number {
  const at = new Map(keys.map((k, i) => [k, i]));
  return edges.reduce((sum, e) => {
    const [a, b] = [at.get(e.a), at.get(e.b)];
    return a === undefined || b === undefined ? sum : sum + e.pairs * Math.abs(a - b);
  }, 0);
}

// The topics with `key` added at the place that keeps all their edges closest to the diagonal.
function insertNearest(keys: string[], key: string, edges: TopicEdge[]): string[] {
  let best: string[] = [];
  let least = Infinity;
  for (let i = 0; i <= keys.length; i++) {
    const order = [...keys.slice(0, i), key, ...keys.slice(i)];
    const n = spread(order, edges);
    if (n < least) [best, least] = [order, n];
  }
  return best;
}

// The matrix's rows and columns. "neighbours" keeps linked topics close, the closer the more pairs
// they share, so they form blocks on the diagonal; topics without an edge come last.
export function orderTopics(topics: MapTopic[], edges: TopicEdge[], order: Order): MapTopic[] {
  const bySize = [...topics].sort((a, b) => b.size - a.size || (a.key < b.key ? -1 : 1));
  if (order === "size") return bySize;
  if (order === "az") return bySize.sort((a, b) => a.label.localeCompare(b.label, "vi"));

  const rank = new Map(bySize.map((t, i) => [t.key, i]));
  const pairs = new Map<string, number>();
  for (const e of edges) {
    pairs.set(`${e.a}\u0000${e.b}`, e.pairs);
    pairs.set(`${e.b}\u0000${e.a}`, e.pairs);
  }
  const between = (a: string, b: string) => pairs.get(`${a}\u0000${b}`) ?? 0;
  const linked = linkedKeys(edges);
  const left = new Set(bySize.filter((t) => linked.has(t.key)).map((t) => t.key)); // largest first
  let placed: string[] = [];
  while (left.size) {
    let next = "";
    let most = 0;
    for (const k of left) {
      const n = placed.reduce((sum, p) => sum + between(k, p), 0);
      if (n > most) [next, most] = [k, n];
    }
    if (next) {
      placed = insertNearest(placed, next, edges);
    } else {
      // Nothing left links to those placed: start again from the strongest edge left.
      const e = edges.filter((x) => left.has(x.a)).reduce((best, x) => (x.pairs > best.pairs ? x : best));
      next = rank.get(e.a)! < rank.get(e.b)! ? e.a : e.b;
      placed.push(next);
    }
    left.delete(next);
  }
  // Early topics were placed before their neighbours were: move each again while that brings links closer.
  for (let moved = true; moved; ) {
    moved = false;
    for (const key of [...placed]) {
      const again = insertNearest(placed.filter((k) => k !== key), key, edges);
      if (spread(again, edges) < spread(placed, edges)) [placed, moved] = [again, true];
    }
  }
  const of = new Map(bySize.map((t) => [t.key, t]));
  return [...placed.map((k) => of.get(k)!), ...bySize.filter((t) => !linked.has(t.key))];
}
