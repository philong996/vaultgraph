// The Bridge notes page's filters, over listFilters.ts, and the buckets of its two values: the
// bars of their histograms, the shades of their cells, and the options of their filters.
import type { S } from "./api/client";
import { binOf } from "./components/Histogram";
import * as list from "./listFilters";
import type { Filter, FilterDef } from "./listFilters";

export type BridgeNoteRow = S["BridgeNote"];

export interface Bucket {
  key: string; // in the URL: "5-10", "20+"
  label: string; // under the bar and in the filter: "5–10%"
  range: string; // in the tooltip: "5% to under 10%"
}

export interface Metric {
  key: "paths" | "spread";
  edges: number[]; // the low end of each bucket; the last is open above
  buckets: Bucket[];
}

function metric(key: Metric["key"], edges: number[], num: (x: number) => string, unit = ""): Metric {
  const show = (x: number) => num(x) + unit;
  const buckets = edges.map((lo, i) => {
    const hi = edges[i + 1];
    return hi === undefined
      ? { key: `${num(lo)}+`, label: `≥ ${show(lo)}`, range: `${show(lo)} or more` }
      : { key: `${num(lo)}-${num(hi)}`, label: `${num(lo)}–${show(hi)}`, range: `${show(lo)} to under ${show(hi)}` };
  });
  return { key, edges, buckets };
}

// Paths is skewed (most notes carry few routes), so its buckets widen as they go up.
export const PATHS = metric("paths", [0, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2], (x) => `${+(100 * x).toFixed(1)}`, "%");
export const SPREAD = metric("spread", [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6], (x) => x.toFixed(1));

export const bucketOf = (m: Metric, r: BridgeNoteRow): number => binOf(r[m.key], m.edges);

// Set by clicking a bar of the metric's histogram, so it has no select of its own.
const byBucket = (m: Metric, label: string): FilterDef<BridgeNoteRow> => ({
  key: m.key,
  label,
  kind: "value",
  hidden: true,
  of: (r) => m.buckets[bucketOf(m, r)].key,
  show: (k) => m.buckets.find((b) => b.key === k)?.label ?? k,
  order: m.buckets.map((b) => b.key),
});

// Key connector first: high on both values, then Paths only, Spread only, neither.
export const KIND_ORDER: BridgeNoteRow["kind"][] = ["Key connector", "Main exit", "Possible connection", "Local note"];

// The four kinds, from which of the two values are high; Main exit first, as the one most worth acting on.
export const KINDS: { name: S["BridgeNote"]["kind"]; paths: boolean; spread: boolean; says: string }[] = [
  { name: "Main exit", paths: true, spread: false, says: "One topic's main door to another. Add a second door." },
  { name: "Key connector", paths: true, spread: true, says: "Topics meet here and many routes need it. Improve this note first." },
  { name: "Possible connection", paths: false, spread: true, says: "Between topics, but not essential. Look here for new ideas." },
  { name: "Local note", paths: false, spread: false, says: "Mostly one topic. No action needed." },
];

// The URL parameter of the open window: a bridge note's path.
export const DETAIL = "detail";
export const bridgeNoteUrl = (path: string) => `/understand/bridge-notes?${new URLSearchParams({ [DETAIL]: path })}`;

export const FILTERS: FilterDef<BridgeNoteRow>[] = [
  { key: "label", label: "Type", kind: "value", of: (r) => r.label ?? "", clears: ["subtype"] },
  { key: "subtype", label: "Subtype", kind: "value", of: (r) => r.subtype ?? list.NO_SUBTYPE },
  { key: "from", label: "From", kind: "value", search: true, of: (r) => r.topic.label },
  { key: "to", label: "To", kind: "value", search: true, of: (r) => r.connects.map((c) => c.topic.label) }, // any of them
  { key: "kind", label: "Kind", kind: "value", of: (r) => r.kind, order: KIND_ORDER },
  byBucket(PATHS, "Paths"),
  byBucket(SPREAD, "Spread"),
];

export const readFilter = (params: URLSearchParams): Filter => list.readFilter(FILTERS, params);
export const applyFilter = (rows: BridgeNoteRow[], f: Filter): BridgeNoteRow[] => list.applyFilter(FILTERS, rows, f);
