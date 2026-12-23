import { describe, expect, it } from "vitest";
import { type Box, layoutTerritory, type TerritoryData } from "../components/territory/territoryLayout";
import { fixedBoxes, freeCorner, zoomedNames } from "../components/territory/zoomedNames";

const TITLES = ["Tea", "The long history of small gardens and of those who kept them", "Rivers", "Weather and the sea", "Glass"];
const data: TerritoryData = {
  continents: [{ id: "c", name: "Orchard", count: 30 }],
  provinces: [{ id: "p", continent: "c", name: "Clay" }],
  dots: Array.from({ length: 30 }, (_, i) => ({ id: `d${i}`, province: "p", title: TITLES[i % 5], label: null, href: "/" })),
  lines: Array.from({ length: 24 }, (_, i) => ({ id: `r${i}`, from: "capital", to: { dot: `d${i}` }, kind: "solid", label: "contribute-to" })),
  capital: { province: "p", title: "This note" },
  seed: "a",
};
const layout = layoutTerritory(data);
const meet = (a: Box, b: Box) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

describe("the names on a zoomed map", () => {
  it("shows more of them, and more of them whole, further in", () => {
    const shown = [0.6, 1.25, 4].map((k) => zoomedNames(data, layout, k));
    const counts = shown.map((n) => n.dots.size);
    const whole = shown.map((n) => [...n.dots.values()].filter((d) => !d.cut).length);
    expect(counts[0]).toBeLessThan(counts[1]);
    expect(counts[2]).toBe(30);
    expect(whole[0]).toBeLessThan(whole[2]);
  });

  it("covers nothing with them", () => {
    for (const k of [1.25, 2, 4]) {
      const names = [...zoomedNames(data, layout, k).dots.values()].map((d) => d.box);
      const fixed = fixedBoxes(layout, new Set(), k);
      names.forEach((n, i) => expect([...fixed, ...names.slice(i + 1)].some((o) => meet(n, o))).toBe(false));
    }
  });

  it("leaves a corner to the zoom buttons that has no name in it", () => {
    const name = (x: number, y: number) => ({ id: "c", coast: [], litCoast: [], name: { lines: ["Orchard"], box: { x, y, w: 100, h: 26 } } });
    const bare = { ...layout, provinces: [], dots: [], lines: [], capital: null };
    expect(freeCorner(data, { ...bare, continents: [name(400, 100)] }, 1)).toBe("top right");
    expect(freeCorner(data, { ...bare, continents: [name(layout.width - 110, 10)] }, 1)).toBe("bottom right");
  });

  it("makes room for the line names hidden at the map's own size", () => {
    const hidden = layout.lines.filter((l) => l.label?.hidden).length;
    expect(hidden).toBeGreaterThan(0);
    expect(zoomedNames(data, layout, 4).labels.size).toBeGreaterThan(0);
  });
});
