// The ids of the areas on a map of topics, and back: a continent per topic, a province per subtopic.
import type { TerritoryData } from "./territoryLayout";
import type { Area } from "./TerritoryMap";

const UNDIVIDED = "*"; // the one province of a topic that isn't split

export const topicId = (topic: string) => `t|${topic}`;
// `subtopic`: its key, null for the notes in no subtopic, undefined when the topic isn't split.
export const provinceId = (topic: string, subtopic: string | null | undefined) => `s|${topic}|${subtopic === undefined ? UNDIVIDED : (subtopic ?? "")}`;

// What an area of the map stands for; `subtopic` is undefined for a whole topic.
export function keysOf(data: TerritoryData, area: Area) {
  if ("continent" in area) {
    const c = data.continents.find((x) => x.id === area.continent)!;
    return { continent: c.id, topic: c.id.slice(2), subtopic: undefined, name: c.name, count: c.count ?? 0 };
  }
  const p = data.provinces.find((x) => x.id === area.province)!;
  return { continent: p.continent, topic: p.continent.slice(2), subtopic: p.id.slice(p.continent.length + 1) || null, name: p.name ?? "", count: p.count ?? 0 };
}
