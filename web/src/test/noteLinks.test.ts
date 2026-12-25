import { describe, expect, it } from "vitest";
import { bend, dotRadius, layersFrom, linksAmong, type Spot } from "../components/territory/noteLinks";

const edges = (...pairs: string[]) => pairs.map(([source, target]) => ({ source, target }));
const from = (start: string, hops: number, notes: string, ...pairs: string[]) => {
  const { distance, lines } = layersFrom(start, linksAmong(notes, edges(...pairs)), hops);
  return { far: Object.fromEntries(distance), lines: lines.map((l) => `${l.a}${l.b}${l.layer}`).sort() };
};

describe("a dot's radius", () => {
  it("grows with the links up to 30", () => {
    expect([0, 1, 10, 30, 31].map((n) => Number(dotRadius(n).toFixed(1)))).toEqual([4, 5.8, 9.8, 14, 14]);
  });
});

describe("the layers around a note", () => {
  it("takes the shortest distance, whatever the links' direction", () => {
    expect(from("A", 3, "ABCD", "AB", "CB", "DC", "DA")).toEqual({ far: { A: 0, B: 1, D: 1, C: 2 }, lines: ["AB1", "AD1", "BC2", "CD2"] });
  });

  it("ends in a cycle, and leaves out the links inside a layer", () => {
    expect(from("A", 3, "ABC", "AB", "BC", "CA")).toEqual({ far: { A: 0, B: 1, C: 1 }, lines: ["AB1", "AC1"] });
  });

  it("stops at the hops asked for", () => {
    const at = (n: number) => from("A", n, "ABCDE", "AB", "BC", "CD", "DE").lines;
    expect([at(1), at(2), at(3)]).toEqual([["AB1"], ["AB1", "BC2"], ["AB1", "BC2", "CD3"]]);
  });

  it("draws a pair joined twice once, and ignores a note linked to itself", () => {
    expect(from("A", 1, "AB", "AB", "BA", "AA").lines).toEqual(["AB1"]);
  });

  it("doesn't go through a note that isn't on the map", () => {
    expect(from("A", 3, "AC", "AB", "BC")).toEqual({ far: { A: 0 }, lines: [] });
  });
});

describe("a line's bend", () => {
  const [a, b]: Spot[] = [{ x: 100, y: 200, r: 7 }, { x: 300, y: 200, r: 7 }];
  const middle = (dots: Spot[], height = 400) => (bend(a, b, [a, b, ...dots], 400, height)[1] - 200) / 2; // px from straight

  it("is the gentlest with nothing in the way", () => {
    expect(middle([])).toBeCloseTo(8);
  });

  it("goes around a dot, on the nearer side", () => {
    expect(middle([{ x: 200, y: 208, r: 7 }])).toBeCloseTo(-8);
    expect(Math.abs(middle([{ x: 200, y: 200, r: 14 }]))).toBeCloseTo(16);
  });

  it("stays inside the map", () => {
    expect(middle([{ x: 200, y: 192, r: 7 }], 205)).toBeCloseTo(-16);
  });
});
