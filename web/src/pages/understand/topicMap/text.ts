import type { S } from "../../../api/client";
import { LABELS } from "../../../components/LabelMark";

export const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

// The types a topic or subtopic has notes of, with how many, always in the same order.
export const byType = (by_label: Record<string, number>) =>
  LABELS.filter((l) => by_label[l]).map((l): [string, number] => [l, by_label[l]]);

// "A ↔ B · 45 pairs · 1 typed": an edge's tooltip and accessible name.
export function edgeText(e: S["TopicEdge"], label: (key: string) => string, normalized = false): string {
  const typed = e.by_kind.relation ? ` · ${e.by_kind.relation} typed` : "";
  return `${label(e.a)} ↔ ${label(e.b)} · ${count(e.pairs, "pair")}${normalized ? ` · ${e.normalized.toFixed(2)} normalized` : ""}${typed}`;
}

// Finds an edge's line or cell again, to give it back the focus when the panel closes.
export const edgeId = (e: S["TopicEdge"]) => `${e.a}~${e.b}`;

export const touches = (e: S["TopicEdge"], topic: string) => e.a === topic || e.b === topic;
