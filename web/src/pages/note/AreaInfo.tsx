import type { S } from "../../api/client";
import { AreaFacts } from "../../components/territory/AreaFacts";
import { keysOf } from "../../components/territory/areas";
import type { Area } from "../../components/territory/TerritoryMap";
import type { TerritoryData } from "../../components/territory/territoryLayout";
import { count } from "../understand/topicMap/text";

// What a topic or subtopic on the note's map is: its size, types, links, and largest subtopics,
// and how it is linked with this note and its topic. `map` is missing until it is loaded.
export function AreaInfo({ area, data, place, map, picked }: { area: Area; data: TerritoryData; place: S["NotePlace"]; map?: S["TopicMap"]; picked: boolean }) {
  const keys = keysOf(data, area);
  const { topic } = place;
  const whole = map?.topics.find((t) => t.key === keys.topic);
  const isTopic = keys.subtopic === undefined;
  const about = isTopic ? whole : whole?.subtopics.find((s) => s.key === keys.subtopic);
  const parent = data.continents.find((c) => c.id === keys.continent)!;
  const linked = keys.count;
  const own = keys.topic === topic.key && (isTopic || keys.subtopic === place.subtopic?.key);
  const edge = isTopic ? map?.edges.find((e) => (e.a === keys.topic && e.b === topic.key) || (e.b === keys.topic && e.a === topic.key)) : undefined;
  return (
    <>
      <AreaFacts name={keys.name} parent={isTopic ? undefined : parent.name} about={about} more={edge && `${edge.pairs} of them to ${topic.label}`} />
      <span>{own ? "This note is in it. " : ""}{linked ? `${count(linked, "note")} linked with this note.` : own ? "" : "No link with this note."}</span>
      {linked ? <span className="muted">{picked ? "Click to show all linked notes again." : "Click to show only these in Linked notes."}</span> : null}
    </>
  );
}
