import { describe, expect, it } from "vitest";
import { contains, problems } from "../components/territory/check";
import { type Continent, type Dot, layoutTerritory, type Line, type Province, type TerritoryData } from "../components/territory/territoryLayout";

const NAMES = ["Orchard", "Tea ceremony", "Mountain railways", "Clay", "History of small gardens", "Rivers", "Glass", "Weather and the sea"];

// A note's map by its counts: the dots in each province of its own continent (0: a muted
// province), in those of the others, its typed relations, and its muted continents.
function noteMap(own: number[], others: number[][] = [], typed = 0, muted = 0): TerritoryData {
  const continents: Continent[] = [];
  const provinces: Province[] = [];
  const dots: Dot[] = [];
  const lines: Line[] = [];
  [own, ...others].forEach((counts, c) => {
    const id = `c${c}`;
    const total = counts.reduce((a, b) => a + b, 0);
    continents.push({ id, name: NAMES[c % NAMES.length], count: total });
    counts.forEach((n, p) => {
      const province = `${id}p${p}`;
      const grey = n === 0 && p > 0;
      provinces.push({ id: province, continent: id, name: counts.length > 1 ? NAMES[(c + p + 1) % NAMES.length] : null, ...(grey ? { muted: true } : { count: n }) });
      for (let i = 0; i < n; i++) dots.push({ id: `${province}d${i}`, province, title: `Note ${i}`, label: "Evergreen", href: "/" });
    });
    if (c) lines.push({ id: `b${c}`, from: "capital", to: { continent: id }, kind: "dashed", marker: total });
  });
  for (let m = 0; m < muted; m++) {
    continents.push({ id: `m${m}`, name: NAMES[(m + 3) % NAMES.length], muted: true });
    provinces.push({ id: `m${m}p`, continent: `m${m}`, name: null, muted: true });
  }
  lines.unshift(...dots.slice(0, typed).map((d): Line => ({ id: `r${d.id}`, from: "capital", to: { dot: d.id }, kind: "solid", label: "contribute-to", arrow: "from" })));
  return { continents, provinces, dots, lines, capital: { province: "c0p0", title: "This note" }, seed: "Evergreen/Some note.md" };
}

// The real vault's hard cases, by shape.
const CASES: [string, TerritoryData][] = [
  ["many of everything", noteMap([23, 3, 1, 0, 0], [[1, 1, 1], [1, 1]], 4, 4)],
  ["the most dots in one province", noteMap([28, 0, 0], [[2], [1]], 0, 1)],
  ["the most dots in another province", noteMap([3, 8, 0], [[2, 1]], 1, 2)],
  ["the most bridges", noteMap([4, 1, 1, 0], [[1], [1], [1]], 0, 0)],
  ["many typed relations", noteMap([14], [[1]], 9, 2)],
  ["one linked note", noteMap([1], [], 0, 2)],
  ["one linked note, in another topic", noteMap([0, 0], [[1]], 0, 0)],
  ["a topic that isn't split, on its own", noteMap([21])],
];

describe("the territory layout", () => {
  it.each(CASES)("fits %s with nothing overlapping", (_, data) => {
    const layout = layoutTerritory(data);
    expect(problems(data, layout)).toEqual([]);
    expect(layout.dots).toHaveLength(data.dots.length);
    expect(layout.lines).toHaveLength(data.lines.length);
  });

  it("writes a relation on its line, never upside down", () => {
    const layout = layoutTerritory(noteMap([14], [[1]], 9, 2));
    const labelled = layout.lines.flatMap((l) => (l.label ? [{ ...l, label: l.label }] : []));
    expect(labelled).toHaveLength(9);
    for (const { points: [a, b], label } of labelled) {
      const length = Math.hypot(b[0] - a[0], b[1] - a[1]);
      expect(Math.abs((b[0] - a[0]) * (label.y - a[1]) - (b[1] - a[1]) * (label.x - a[0])) / length).toBeLessThan(0.01);
      expect(length).toBeGreaterThan(label.w + 40);
      expect(Math.abs(label.angle)).toBeLessThanOrEqual(90);
    }
  });

  it("hides the names of lines too close together, and keeps the others", () => {
    const layout = layoutTerritory(noteMap([26], [], 24));
    const hidden = layout.lines.filter((l) => l.label?.hidden).length;
    expect(hidden).toBeGreaterThan(0);
    expect(hidden).toBeLessThan(24);
    expect(problems(noteMap([26], [], 24), layout)).toEqual([]);
    expect(layoutTerritory(noteMap([5], [], 2)).lines.some((l) => l.label?.hidden)).toBe(false);
  });

  it("draws the same map for the same data, and another for another seed", () => {
    const data = CASES[0][1];
    expect(layoutTerritory(structuredClone(data))).toEqual(layoutTerritory(data));
    expect(layoutTerritory({ ...data, seed: "Evergreen/Other.md" })).not.toEqual(layoutTerritory(data));
  });

  it("draws a shorter map for a note with fewer links", () => {
    expect(layoutTerritory(noteMap([1])).height).toBeLessThan(layoutTerritory(CASES[0][1]).height / 2);
  });

  it("closes the coast around the provinces left when the muted ones are hidden", () => {
    const [home, other] = layoutTerritory(CASES[0][1]).continents;
    expect(home.litCoast).not.toEqual(home.coast);
    expect(home.litCoast.length).toBeGreaterThan(10);
    expect(other.litCoast).toEqual(other.coast);
  });

  // What the Topic map would draw: no capital, no dots, lines between continents. Its lines may
  // pass over a name, as they are many; the lands and names may not meet.
  it("holds a whole vault's topics", () => {
    const split = [4, 5, 3, 5, 3, 4, 4, 3, 3, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1];
    const continents = split.map((_, c): Continent => ({ id: `c${c}`, name: NAMES[c % NAMES.length], count: 100 - 4 * c }));
    const provinces = split.flatMap((n, c) => Array.from({ length: n }, (_, p): Province => ({ id: `c${c}p${p}`, continent: `c${c}`, name: n > 1 ? NAMES[(c + p) % NAMES.length] : null, count: 9, weight: 12 - p })));
    const lines = Array.from({ length: 30 }, (_, i): Line => ({ id: `l${i}`, from: { continent: `c${i % 7}` }, to: { continent: `c${7 + (i % 13)}` }, kind: "dashed" }));
    const data: TerritoryData = { continents, provinces, dots: [], lines, capital: null, seed: "topics" };
    const layout = layoutTerritory(data);
    expect(problems(data, layout).filter((p) => !p.startsWith("line"))).toEqual([]);
    expect(layout.lines).toHaveLength(30);
  });

  // A topic's page: no capital, every note of the first continent, a line from it to each other one.
  // By the shapes of the real vault's topics whose lines are hardest to draw, and its largest.
  const topicPage = (own: number[], others: number[][], seed: string): TerritoryData => {
    const d = noteMap(own, others);
    return { ...d, capital: null, seed, lines: d.lines.map((l) => ({ ...l, from: { continent: "c0" } })) };
  };
  it.each([
    ["the largest topic", [43, 36, 30, 11], [[2, 12, 14], [1]]],
    ["many linked topics", [31, 25, 8, 8, 5], [[2, 1, 2], [2], [1, 1], [1], [1], [1]]],
    ["a small topic with many links", [18], [[1, 1], [2], [1], [1]]],
    ["eight linked topics", [31, 30, 24], [[1, 1], [1], [2, 1], [1], [1], [2], [1, 1], [1]]],
  ] as [string, number[], number[][]][])("draws %s with its lines clear of names and other topics", (_, own, others) => {
    for (const seed of ["a", "b", "c"]) {
      const data = topicPage(own, others, seed);
      const layout = layoutTerritory(data);
      expect(problems(data, layout)).toEqual([]);
      layout.lines.forEach((l, i) => {
        const third = layout.continents.filter((c) => c.id !== "c0" && c.id !== (data.lines[i].to as { continent: string }).continent);
        expect(third.filter((c) => l.points.some((p) => contains(c.coast, p)))).toEqual([]);
      });
    }
  });
});
