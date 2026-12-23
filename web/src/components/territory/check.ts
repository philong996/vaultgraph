// What is wrong with a layout, for the tests: things that overlap, dots outside their province,
// provinces that aren't one piece inside their continent.
import type { Point } from "./grow";
import { type Box, labelBoxes, lineCrosses, type TerritoryData, type TerritoryLayout } from "./territoryLayout";

export function contains(ring: Point[], [x, y]: Point): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [ax, ay] = ring[i];
    const [bx, by] = ring[j];
    if (ay > y !== by > y && x < ((bx - ax) * (y - ay)) / (by - ay) + ax) inside = !inside;
  }
  return inside;
}

const meet = (a: Box, b: Box) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

export function problems(data: TerritoryData, layout: TerritoryLayout): string[] {
  const found: string[] = [];
  const boxes: { what: string; box: Box }[] = [
    ...layout.continents.map((c) => ({ what: `name ${c.id}`, box: c.name.box })),
    ...layout.provinces.flatMap((p) => (p.name ? [{ what: `name ${p.id}`, box: p.name.box }] : [])),
    ...layout.dots.flatMap((d) => [{ what: `dot ${d.id}`, box: { x: d.x - 6, y: d.y - 6, w: 12, h: 12 } }]),
    ...layout.lines.flatMap((l) => [
      ...(l.label && !l.label.hidden ? labelBoxes(l.label).map((box) => ({ what: `label ${l.id}`, box })) : []),
      ...(l.marker ? [{ what: `marker ${l.id}`, box: { x: l.marker[0] - 14, y: l.marker[1] - 14, w: 28, h: 28 } }] : []),
    ]),
    ...(layout.capital ? [{ what: "title capital", box: layout.capital.text.box }] : []),
  ];
  boxes.forEach((a, i) => boxes.slice(i + 1).forEach((b) => a.what !== b.what && meet(a.box, b.box) && found.push(`${a.what} meets ${b.what}`)));
  for (const l of layout.lines) {
    for (const b of boxes) if (!/^(dot|marker)/.test(b.what) && b.what !== `label ${l.id}` && lineCrosses(l.points, b.box)) found.push(`line ${l.id} crosses ${b.what}`);
  }
  for (const b of boxes) if (b.box.x < 0 || b.box.y < 0 || b.box.x + b.box.w > layout.width || b.box.y + b.box.h > layout.height) found.push(`${b.what} leaves the map`);
  const border = new Map(layout.provinces.map((p) => [p.id, p.border]));
  const coast = new Map(layout.continents.map((c) => [c.id, c.coast]));
  data.dots.forEach((d, i) => {
    const at = layout.dots[i];
    if (!contains(border.get(d.province)!, [at.x, at.y])) found.push(`dot ${d.id} is outside its province`);
  });
  const corners = (ring: Point[]) => new Set(ring.map((p) => p.join()));
  for (const c of data.continents) {
    const mine = data.provinces.filter((p) => p.continent === c.id);
    const whole = coast.get(c.id)!;
    const area = (ring: Point[]) => Math.abs(ring.reduce((s, p, i) => s + p[0] * ring[(i + 1) % ring.length][1] - p[1] * ring[(i + 1) % ring.length][0], 0)) / 2;
    // Each province is one piece with no holes, and together they fill the continent.
    const parts = mine.reduce((s, p) => s + area(border.get(p.id)!), 0);
    if (Math.abs(parts - area(whole)) > 1) found.push(`the provinces of ${c.id} don't fill it`);
    if (mine.length > 1) {
      for (const p of mine) {
        const own = corners(border.get(p.id)!);
        const touches = mine.some((o) => o !== p && border.get(o.id)!.some((q) => own.has(q.join())));
        if (!touches) found.push(`province ${p.id} touches no other`);
      }
    }
    for (const o of data.continents) {
      if (o.id < c.id && coast.get(o.id)!.some((q) => contains(whole, q))) found.push(`continents ${o.id} and ${c.id} meet`);
    }
  }
  return found;
}
