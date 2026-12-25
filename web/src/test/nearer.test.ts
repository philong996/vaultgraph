import { describe, expect, it } from "vitest";
import { nearer } from "../components/territory/nearer";
import { linksAmong } from "../components/territory/noteLinks";
import type { TerritoryData, TerritoryLayout } from "../components/territory/territoryLayout";

// Dots of provinces "p" (lower case) and "q" (upper case), at these places on one row.
const row = (places: Record<string, number>, links: string[] | undefined, radius: Record<string, number> = {}, name?: number) => {
  const ids = Object.keys(places);
  const data = {
    continents: [], provinces: [], lines: [], capital: null, seed: "s",
    dots: ids.map((id) => ({ id, province: id < "a" ? "q" : "p", title: id, label: null, href: "", radius: radius[id] })),
    links: links && linksAmong(ids, links.map(([source, target]) => ({ source, target }))),
  } satisfies TerritoryData;
  const layout: TerritoryLayout = {
    width: 1080, height: 400, continents: [], lines: [], capital: null,
    provinces: name === undefined ? [] : [{ id: "p", border: [], name: { lines: ["p"], box: { x: name, y: 0, w: 20, h: 10 } } }],
    dots: ids.map((id) => ({ id, x: places[id], y: 0 })),
  };
  return Object.fromEntries(nearer(data, layout).dots.map((d) => [d.id, d.x]));
};

describe("bringing linked notes nearer", () => {
  it("trades places inside a province when that shortens the links", () => {
    expect(row({ a: 0, b: 50, c: 100, d: 150 }, ["ad", "bc"])).toEqual({ a: 100, b: 50, c: 0, d: 150 });
  });

  it("goes nearer to a note of another province, which stays in its own", () => {
    expect(row({ a: 0, b: 100, Q: 200 }, ["aQ"])).toEqual({ a: 100, b: 0, Q: 200 });
  });

  it("changes nothing without links, or when no trade helps", () => {
    const places = { a: 0, b: 50, c: 100 };
    expect(row(places, undefined)).toEqual(places);
    expect(row(places, [])).toEqual(places);
    expect(row(places, ["ab", "bc"])).toEqual(places);
  });

  it("doesn't put a large dot where it would touch another, or a name", () => {
    const places = { a: 0, b: 100, c: 125, Q: 200 };
    expect(row(places, ["aQ"], { a: 7 }).a).toBe(125);
    expect(row(places, ["aQ"], { a: 14 }).a).toBe(0); // 25 px from b or c is too near
    expect(row({ a: 0, b: 100, Q: 200 }, ["aQ"], { a: 14 }).a).toBe(100);
    expect(row({ a: 0, b: 100, Q: 200 }, ["aQ"], { a: 14 }, 110).a).toBe(0);
  });
});
