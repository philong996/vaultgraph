// The Topic clusters URLs. A topic has no id that outlives a sync, so it is addressed by
// any note in it: /understand/topic-clusters?topic=<path> opens the topic holding that note.
import type { S } from "./api/client";

export const TOPICS_PATH = "/understand/topic-clusters";

export function topicUrl(note: string): string {
  return `${TOPICS_PATH}?${new URLSearchParams({ topic: note })}`;
}

export function topicOf(clusters: S["TopicClusters"], note: string): S["Topic"] | undefined {
  return clusters.topics.find((t) => t.notes.some((n) => n.path === note));
}
