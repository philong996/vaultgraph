import type { S } from "../../../api/client";

export const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

// "A ↔ B · 45 pairs · 1 typed": an edge's tooltip and accessible name.
export function edgeText(e: S["TopicEdge"], label: (key: string) => string, normalized = false): string {
  const typed = e.by_kind.relation ? ` · ${e.by_kind.relation} typed` : "";
  return `${label(e.a)} ↔ ${label(e.b)} · ${count(e.pairs, "pair")}${normalized ? ` · ${e.normalized.toFixed(2)} normalized` : ""}${typed}`;
}

// Finds an edge's line or cell again, to give it back the focus when the panel closes.
export const edgeId = (e: S["TopicEdge"]) => `${e.a}~${e.b}`;

export const touches = (e: S["TopicEdge"], topic: string) => e.a === topic || e.b === topic;
