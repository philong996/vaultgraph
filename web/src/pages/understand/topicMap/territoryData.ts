// A topic's page's map, as plain data for TerritoryMap: the topic with every note of it, and the
// topics it is linked to with the notes it is linked with there, a dashed line to each.
// The topic's own dots are sized by their links in it. With `edges`, linked notes are put nearer.
import type { S } from "../../../api/client";
import { provinceId, topicId } from "../../../components/territory/areas";
import { dotRadius, linksAmong } from "../../../components/territory/noteLinks";
import type { Continent, Dot, Line, Province, TerritoryData } from "../../../components/territory/territoryLayout";
import { NO_SUBTOPIC } from "../../../topics";
import { edgeId, edgeText, touches } from "./text";

type Topic = S["Topic"];

export function topicTerritory(topic: Topic, clusters: S["TopicClusters"], map: S["TopicMap"], bridges: S["BridgeNote"][], edges?: S["EdgeRow"][]): TerritoryData {
  const continents: Continent[] = [];
  const provinces: Province[] = [];
  const dots: Dot[] = [];
  const add = (t: Topic, notes: S["TopicNote"][], unit?: string) => {
    continents.push({ id: topicId(t.key), name: t.label, count: notes.length, unit });
    const put = (key: string | null | undefined, name: string | null, mine: S["TopicNote"][]) => {
      if (!mine.length) return;
      const id = provinceId(t.key, key);
      provinces.push({ id, continent: topicId(t.key), name, count: mine.length, unit });
      for (const n of mine) dots.push({ id: n.path, province: id, title: n.title, label: n.label ?? null, href: `/note?path=${encodeURIComponent(n.path)}`, radius: t === topic ? dotRadius(n.links) : undefined });
    };
    if (!t.subtopics.length) return put(undefined, null, notes);
    const inSubtopic = new Map(t.subtopics.flatMap((s) => s.notes.map((n) => [n.path, s.key] as const)));
    for (const s of t.subtopics) put(s.key, s.label, notes.filter((n) => inSubtopic.get(n.path) === s.key));
    put(null, NO_SUBTOPIC, notes.filter((n) => !inSubtopic.has(n.path)));
  };

  add(topic, topic.notes);
  const reached = new Map<string, Set<string>>(); // per other topic, its notes linked with this one's
  for (const c of bridges.filter((b) => b.topic.key === topic.key).flatMap((b) => b.connects)) {
    const paths = reached.get(c.topic.key) ?? new Set();
    c.notes.forEach((n) => paths.add(n.path));
    reached.set(c.topic.key, paths);
  }
  const label = (key: string) => clusters.topics.find((t) => t.key === key)?.label ?? key;
  const lines = map.edges.filter((e) => touches(e, topic.key)).flatMap((e): Line[] => {
    const other = clusters.topics.find((t) => t.key === (e.a === topic.key ? e.b : e.a));
    const linked = other?.notes.filter((n) => reached.get(other.key)?.has(n.path));
    if (!other || !linked?.length) return []; // read across a sync: the next read agrees
    add(other, linked, "linked note");
    return [{ id: edgeId(e), from: { continent: topicId(topic.key) }, to: { continent: topicId(other.key) }, kind: "dashed", marker: e.pairs, name: edgeText(e, label) }];
  });
  return { continents, provinces, dots, lines, capital: null, links: edges && linksAmong(dots.map((d) => d.id), edges), seed: topic.key };
}
