// The names a zoomed map has room for. Zooming spreads the shapes and not the text, so each step
// in makes room for more of the dots' titles, and for line labels hidden at the map's own size.
import { type Box, labelBoxes, lineCrosses, type TerritoryData, type TerritoryLayout } from "./territoryLayout";
import { textWidth } from "./text";

export const CAPITAL_NAME = 29; // from the capital's middle down to its name's, at every zoom
const SIZE = 12; // font size, as in styles.css
const HEIGHT = 16;
const SHORT = 130; // a longer title is cut to this where all of it doesn't fit
const LONG = 260;
const OFF = 11; // from a dot's middle to its title, or its radius when it is larger
const DOT = 8; // the radius kept clear around a dot, or its own when it is larger
const GAP = 2;

export type Side = "right" | "left" | "below" | "above";
export interface DotName { side: Side; width: number; cut: boolean; box: Box }
export interface ZoomedNames { dots: Map<string, DotName>; labels: Set<string> } // by dot and line id

export type Radius = (dot: string) => number | undefined; // of a dot with a size of its own, in pixels

const around = (x: number, y: number, w: number, h = w): Box => ({ x: x - w / 2, y: y - h / 2, w, h });
const meets = (a: Box, b: Box) => a.x < b.x + b.w + GAP && b.x < a.x + a.w + GAP && a.y < b.y + b.h + GAP && b.y < a.y + a.h + GAP;

// What is drawn on the map at `scale` (pixels per unit of the layout) whatever the zoom, in pixels.
export function fixedBoxes(layout: TerritoryLayout, muted: Set<string>, scale: number, radius?: Radius): Box[] {
  const at = (b: Box) => around((b.x + b.w / 2) * scale, (b.y + b.h / 2) * scale, b.w + 8, b.h);
  const { capital } = layout;
  return [
    // A continent's name stands on its coast; the other names are in the middle of their place.
    ...layout.continents.map(({ id, name: { box } }) => (muted.has(id) ? at(box) : { x: (box.x + box.w / 2) * scale - box.w / 2 - 4, y: (box.y + box.h) * scale - box.h, w: box.w + 8, h: box.h })),
    ...layout.provinces.flatMap((p) => (p.name ? [at(p.name.box)] : [])),
    ...layout.dots.map((d) => around(d.x * scale, d.y * scale, 2 * Math.max(DOT, radius?.(d.id) ?? 0))),
    ...layout.lines.flatMap((l) => [
      ...(l.label && !l.label.hidden ? labelBoxes({ ...l.label, x: l.label.x * scale, y: l.label.y * scale }) : []),
      ...(l.marker ? [around(l.marker[0] * scale, l.marker[1] * scale, 30)] : []),
    ]),
    ...(capital ? [around(capital.x * scale, capital.y * scale, 38), around(capital.x * scale, capital.y * scale + CAPITAL_NAME, capital.text.box.w + 8, 18)] : []),
  ];
}

// The first corner of the map where the zoom buttons cover no name, dot, or marker.
const BUTTONS = { w: 150, h: 46 };
export type Corner = "top right" | "bottom right" | "top left" | "bottom left";
export function freeCorner(data: TerritoryData, layout: TerritoryLayout, scale: number, radius?: Radius): Corner {
  const boxes = fixedBoxes(layout, new Set(data.continents.filter((c) => c.muted).map((c) => c.id)), scale, radius);
  const corners: Corner[] = ["top right", "bottom right", "top left", "bottom left"];
  const at = (c: Corner): Box => ({ x: c.endsWith("right") ? layout.width * scale - BUTTONS.w : 0, y: c.startsWith("top") ? 0 : layout.height * scale - BUTTONS.h, ...BUTTONS });
  return corners.find((c) => !boxes.some((b) => meets(at(c), b))) ?? corners[0];
}

export function zoomedNames(data: TerritoryData, layout: TerritoryLayout, scale: number, radius?: Radius): ZoomedNames {
  const boxes = fixedBoxes(layout, new Set(data.continents.filter((c) => c.muted).map((c) => c.id)), scale, radius);
  const lines = layout.lines.map((l) => ({ id: l.id, points: l.points.map(([x, y]): [number, number] => [x * scale, y * scale]) }));
  const [width, height] = [layout.width * scale, layout.height * scale];
  const free = (b: Box, own?: string) =>
    b.x >= 2 && b.y >= 2 && b.x + b.w <= width - 2 && b.y + b.h <= height - 2 && !boxes.some((o) => meets(b, o)) && !lines.some((l) => l.id !== own && lineCrosses(l.points, b));

  const labels = new Set<string>();
  for (const l of layout.lines) {
    if (!l.label?.hidden) continue;
    const parts = labelBoxes({ ...l.label, x: l.label.x * scale, y: l.label.y * scale });
    if (!parts.every((b) => free(b, l.id))) continue;
    labels.add(l.id);
    boxes.push(...parts);
  }

  const coasts = layout.continents.map((c) => [...c.coast, ...c.coast.slice(0, 1)].map(([x, y]): [number, number] => [x * scale, y * scale]));
  const onCoast = (b: Box) => coasts.some((c) => lineCrosses(c, b));

  // The notes with a line first, as they matter most.
  const linked = new Set(data.lines.flatMap((l) => (typeof l.to === "object" && "dot" in l.to ? [l.to.dot] : [])));
  const order = data.dots.map((d, i) => ({ d, at: layout.dots[i] })).sort((a, b) => Number(linked.has(b.d.id)) - Number(linked.has(a.d.id)));
  const dots = new Map<string, DotName>();
  for (const { d, at } of order) {
    const full = textWidth(d.title, SIZE) + 4;
    const [x, y] = [at.x * scale, at.y * scale];
    const off = Math.max(OFF, radius?.(d.id) ?? 0);
    const options = [...new Set([Math.min(full, LONG), Math.min(full, SHORT)])].flatMap((w): DotName[] => {
      const name = (side: Side, bx: number, by: number) => ({ side, width: w, cut: w < full, box: { x: bx, y: by, w, h: HEIGHT } });
      return [
        name("right", x + off, y - HEIGHT / 2),
        name("left", x - off - w, y - HEIGHT / 2),
        name("below", x - w / 2, y + off),
        name("above", x - w / 2, y - off - HEIGHT),
      ];
    });
    // Across a coast only where there is no other place: its thick line is hard to read over.
    const fits = options.filter((o) => free(o.box));
    const found = fits.find((o) => !onCoast(o.box)) ?? fits[0];
    if (!found) continue;
    dots.set(d.id, found);
    boxes.push(found.box);
  }
  return { dots, labels };
}
