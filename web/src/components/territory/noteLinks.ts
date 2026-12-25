// The links around one note on a territory map, with no DOM: how large its dot is, which notes
// it reaches in how many steps, and how the line of each link bends around the other dots.
import type { Point } from "./grow";

const FULL = 30; // links from which a dot is no larger

// A dot's radius in pixels, its ring included: the area grows with the links.
export const dotRadius = (links: number) => 4 + 10 * Math.sqrt(Math.min(links, FULL) / FULL);

export type Links = Map<string, Set<string>>; // per note, those it is linked with, either way
export interface NoteLine { a: string; b: string; layer: number } // a before b; the layer it leads to, from 1

// The links between these notes, each pair once however many edges join it.
export function linksAmong(notes: Iterable<string>, edges: { source: string; target: string }[]): Links {
  const links: Links = new Map([...notes].map((n) => [n, new Set<string>()]));
  for (const { source, target } of edges) {
    if (source === target || !links.has(source) || !links.has(target)) continue;
    links.get(source)!.add(target);
    links.get(target)!.add(source);
  }
  return links;
}

// Each note at most `hops` steps from `start`, with its shortest distance, and the lines that lead
// from each layer to the next. Links inside a layer are left out.
export function layersFrom(start: string, links: Links, hops: number): { distance: Map<string, number>; lines: NoteLine[] } {
  const distance = new Map([[start, 0]]);
  const lines: NoteLine[] = [];
  let edge = [start];
  for (let layer = 1; layer <= hops && edge.length; layer++) {
    const next: string[] = [];
    for (const from of edge) {
      for (const to of links.get(from) ?? []) {
        if (!distance.has(to)) {
          distance.set(to, layer);
          next.push(to);
        }
        if (distance.get(to) === layer) lines.push(from < to ? { a: from, b: to, layer } : { a: to, b: from, layer });
      }
    }
    edge = next;
  }
  return { distance, lines };
}

export interface Spot { x: number; y: number; r: number }

const BENDS = [0.04, 0.08, 0.12, 0.18, 0.25].flatMap((b) => [b, -b]); // how far its middle is from straight, over its length
const STEPS = 32;
const CLEAR = 1; // between a line and a dot

// The control point of the curve between two dots: of the gentlest bends, the one that crosses the
// fewest other dots, inside the map.
export function bend(a: Spot, b: Spot, dots: Spot[], width: number, height: number): Point {
  let best: { control: Point; crossed: number } | null = null;
  for (const by of BENDS) {
    const control: Point = [(a.x + b.x) / 2 - (b.y - a.y) * by * 2, (a.y + b.y) / 2 + (b.x - a.x) * by * 2];
    const points = Array.from({ length: STEPS + 1 }, (_, i): Point => {
      const [t, u] = [i / STEPS, 1 - i / STEPS];
      return [u * u * a.x + 2 * u * t * control[0] + t * t * b.x, u * u * a.y + 2 * u * t * control[1] + t * t * b.y];
    });
    const outside = points.some(([x, y]) => x < 0 || y < 0 || x > width || y > height);
    const crossed = outside ? Infinity : dots.filter((d) => d !== a && d !== b && points.some(([x, y]) => Math.hypot(x - d.x, y - d.y) < d.r + CLEAR)).length;
    if (!best || crossed < best.crossed) best = { control, crossed };
    if (!crossed) break;
  }
  return best!.control;
}
