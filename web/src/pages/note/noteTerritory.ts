// The note page's map, as plain data for TerritoryMap: a continent per topic, a province per
// subtopic, a dot per linked note, a solid line per typed relation, a dashed one per bridge.
import type { S } from "../../api/client";
import type { Continent, Dot, Line, Province, TerritoryData } from "../../components/territory/territoryLayout";
import type { MapFilter } from "./mapFilter";

type NoteTopic = S["NoteTopic"];

// A relation points from the note it is written in, as it reads: this note is the line's start.
const ARROWS = { out: "to", in: "from", both: "both" } as const;
const UNDIVIDED = "*"; // the one province of a topic that isn't split
export const topicId = (topic: string) => `t|${topic}`;
export const provinceId = (place: S["NotePlace"]) => `s|${place.topic.key}|${place.subtopic ? (place.subtopic.key ?? "") : UNDIVIDED}`;

export function noteTerritory(linked: S["LinkedNotes"], topic: NoteTopic): TerritoryData {
  const mapped = linked.notes.filter((n) => n.place);
  const continents = new Map<string, Continent>();
  const provinces = new Map<string, Province>();
  const add = (place: S["NotePlace"], count: 0 | 1) => {
    const t = topicId(place.topic.key);
    const c = continents.get(t) ?? { id: t, name: place.topic.label };
    if (count) c.count = (c.count ?? 0) + 1;
    continents.set(t, c);
    const s = provinceId(place);
    const p = provinces.get(s) ?? { id: s, continent: t, name: place.subtopic?.label ?? null };
    if (count) p.count = (p.count ?? 0) + 1;
    provinces.set(s, p);
  };
  add(topic, 0); // the note's own place first, even with no linked note in it
  for (const n of [...topic.bridges.flatMap((b) => b.notes.slice(0, 1).map((p) => mapped.find((m) => m.path === p)!)), ...mapped]) {
    if (!continents.has(topicId(n.place!.topic.key))) continents.set(topicId(n.place!.topic.key), { id: topicId(n.place!.topic.key), name: n.place!.topic.label });
  }
  for (const n of mapped) add(n.place!, 1);

  for (const near of topic.nearby) {
    if (near.kind === "subtopic") {
      const id = `s|${topic.topic.key}|${near.key}`;
      provinces.set(id, { id, continent: topicId(topic.topic.key), name: near.label, muted: true, hint: `Subtopic of ${topic.topic.label}` });
    } else {
      const id = topicId(near.key);
      continents.set(id, { id, name: near.label, muted: true, hint: "Topic" });
      provinces.set(`s|${near.key}|${UNDIVIDED}`, { id: `s|${near.key}|${UNDIVIDED}`, continent: id, name: null, muted: true });
    }
  }

  const typed = (n: S["LinkedNote"]) => n.relations.find((r) => r.kind === "relation");
  const dots = mapped.map((n): Dot => ({
    id: n.path,
    province: provinceId(n.place!),
    title: n.title,
    label: n.label ?? null,
    href: `/note?path=${encodeURIComponent(n.path)}`,
  }));
  const relations = mapped.flatMap((n): Line[] => {
    const r = typed(n);
    return r ? [{ id: `r|${n.path}`, from: "capital", to: { dot: n.path }, kind: "solid", label: r.name, arrow: ARROWS[r.direction] }] : [];
  });
  const bridges = topic.bridges.map((b): Line => ({
    id: `b|${b.topic.key}`, from: "capital", to: { continent: topicId(b.topic.key) }, kind: "dashed", marker: b.notes.length,
    name: `Bridge to ${b.topic.label}, ${b.notes.length} note${b.notes.length === 1 ? "" : "s"}`,
  }));

  return {
    continents: [...continents.values()],
    provinces: [...provinces.values()],
    dots,
    lines: [...relations, ...bridges],
    capital: { province: provinceId(topic), title: "This note" },
    seed: linked.path,
  };
}

// What an area of the map stands for; `subtopic` is undefined for a whole topic.
export function keysOf(data: TerritoryData, area: { continent: string } | { province: string }) {
  if ("continent" in area) {
    const c = data.continents.find((x) => x.id === area.continent)!;
    return { continent: c.id, topic: c.id.slice(2), subtopic: undefined, name: c.name, linked: c.count ?? 0 };
  }
  const p = data.provinces.find((x) => x.id === area.province)!;
  return { continent: p.continent, topic: p.continent.slice(2), subtopic: p.id.slice(p.continent.length + 1) || null, name: p.name ?? "", linked: p.count ?? 0 };
}

// The place a click on the map picks, from the id of the continent or province.
export function filterOf(data: TerritoryData, area: { continent: string } | { province: string }): MapFilter {
  if ("continent" in area) {
    const c = data.continents.find((x) => x.id === area.continent)!;
    return { topic: c.id.slice(2), name: `Topic: ${c.name}` };
  }
  const p = data.provinces.find((x) => x.id === area.province)!;
  const topic = p.continent.slice(2);
  const key = p.id.slice(p.continent.length + 1);
  return { topic, subtopic: key || null, name: `Subtopic: ${p.name}` };
}

// The other way: the area of the map a filter stands for.
export function areaOf(data: TerritoryData, f: MapFilter): { continent: string } | { province: string } | null {
  if (f.subtopic === undefined) return { continent: topicId(f.topic) };
  const p = data.provinces.find((x) => x.id === `s|${f.topic}|${f.subtopic ?? ""}`);
  return p ? { province: p.id } : null;
}
