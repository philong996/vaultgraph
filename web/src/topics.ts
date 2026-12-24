// The Topic clusters URLs. A topic has no id that outlives a sync, so it is addressed by
// any note in it: /understand/topic-clusters?topic=<path> opens the topic holding that note.
import type { S } from "./api/client";

export const NO_SUBTOPIC = "In no subtopic"; // the notes of a split topic that are in none, as the API names them
export const TOPICS_PATH = "/understand/topic-clusters";

export function topicUrl(note: string): string {
  return `${TOPICS_PATH}?${new URLSearchParams({ topic: note })}`;
}

// The topic holding the note, then its subtopic, and so on down the layers; empty without one.
export function topicPath(clusters: S["TopicClusters"], note: string): S["Topic"][] {
  const path: S["Topic"][] = [];
  let layer: S["Topic"][] | undefined = clusters.topics;
  while (layer) {
    const topic: S["Topic"] | undefined = layer.find((t) => t.notes.some((n) => n.path === note));
    if (!topic) break;
    path.push(topic);
    layer = topic.subtopics;
  }
  return path;
}

export function topicOf(clusters: S["TopicClusters"], note: string): S["Topic"] | undefined {
  return topicPath(clusters, note)[0];
}
