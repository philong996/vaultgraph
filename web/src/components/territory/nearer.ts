// Brings linked notes nearer to each other on a finished map: two dots of a province trade places
// when that makes their links shorter, until none does. The places stay, so do the map's shapes
// and names, and the same data gives the same map.
import type { Box, TerritoryData, TerritoryLayout } from "./territoryLayout";

export const DOT_RADIUS = 7; // of a dot with no size of its own, in pixels, as in styles.css
const GAP = 6; // least between two dots' edges after a trade, unless they were nearer
const NAME_GAP = 1; // and between a dot and a name or a number
const ROUNDS = 50; // far more than it takes

const away = (x: number, y: number, b: Box) => Math.hypot(Math.max(b.x - x, 0, x - b.x - b.w), Math.max(b.y - y, 0, y - b.y - b.h));

export function nearer(data: TerritoryData, layout: TerritoryLayout): TerritoryLayout {
  const { links } = data;
  if (!links) return layout;
  const radius = data.dots.map((d) => d.radius ?? DOT_RADIUS);
  const spots = layout.dots.map(({ x, y }) => ({ x, y }));
  const at = [...spots.keys()]; // the place of each dot
  const index = new Map(data.dots.map((d, i) => [d.id, i]));
  const linked = data.dots.map((d) => [...(links.get(d.id) ?? [])].flatMap((id) => index.get(id) ?? []));

  // How large a dot may be in each place, for the names and numbers around it.
  const boxes: Box[] = [
    ...layout.continents.map((c) => c.name.box),
    ...layout.provinces.flatMap((p) => (p.name ? [p.name.box] : [])),
    ...layout.lines.flatMap(({ marker: m }) => (m ? [{ x: m[0] - 14, y: m[1] - 14, w: 28, h: 28 }] : [])),
  ];
  const room = spots.map((s, i) => Math.max(radius[i], Math.min(...boxes.map((b) => away(s.x, s.y, b) - NAME_GAP))));

  const between = (p: number, q: number) => Math.hypot(spots[p].x - spots[q].x, spots[p].y - spots[q].y);
  const length = (i: number) => linked[i].reduce((sum, j) => sum + between(at[i], at[j]), 0);
  const fits = (i: number) => radius[i] <= room[at[i]] && radius.every((r, j) => j === i || between(at[i], at[j]) >= radius[i] + r + GAP);
  const trade = (i: number, j: number) => ([at[i], at[j]] = [at[j], at[i]]);

  const groups = new Map<string, number[]>();
  data.dots.forEach((d, i) => groups.set(d.province, [...(groups.get(d.province) ?? []), i]));
  for (let round = 0, moved = true; moved && round < ROUNDS; round++) {
    moved = false;
    for (const group of groups.values()) {
      group.forEach((i, n) => {
        for (const j of group.slice(n + 1)) {
          const before = length(i) + length(j);
          trade(i, j);
          // The smaller dot always fits where the larger one was.
          const larger = radius[i] >= radius[j] ? i : j;
          if (length(i) + length(j) < before - 0.01 && (radius[i] === radius[j] || fits(larger))) moved = true;
          else trade(i, j);
        }
      });
    }
  }
  return { ...layout, dots: layout.dots.map((d, i) => ({ ...d, ...spots[at[i]] })) };
}
