import type { S } from "../../api/client";

type LinkedNote = S["LinkedNote"];

// A topic, or one of its subtopics, picked on the note page's map. `subtopic` is undefined for
// the whole topic, and null for the notes of a split topic that are in no subtopic.
export interface MapFilter {
  topic: string;
  subtopic?: string | null;
  name: string; // "Topic: Apache Spark"
}

export const inFilter = (n: LinkedNote, f: MapFilter): boolean =>
  n.place?.topic.key === f.topic && (f.subtopic === undefined || (!!n.place.subtopic && n.place.subtopic.key === f.subtopic));

// The same place picked again: that clears the filter.
export const sameFilter = (a: MapFilter | null, b: MapFilter): boolean => a?.topic === b.topic && a.subtopic === b.subtopic;
