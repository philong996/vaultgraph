// The Reading gap page's filters, over listFilters.ts.
import type { S } from "./api/client";
import * as list from "./listFilters";
import type { Filter, FilterDef } from "./listFilters";

export type ReadingGapRow = S["ReadingGapRow"];

// How far a Literature note has been turned into Evergreen notes, block by block.
const PROGRESS: Record<string, string> = {
  "not-started": "Not started (no text)",
  "no-blocks": "No blocks (no Content, or not embedded)",
  "none-linked": "No block linked",
  "some-linked": "Some blocks linked",
  "all-linked": "Every block linked",
};

export function progress(r: ReadingGapRow): string {
  if (r.empty) return "not-started";
  if (!r.blocks) return "no-blocks";
  if (!r.linked_blocks) return "none-linked";
  return r.linked_blocks < r.blocks ? "some-linked" : "all-linked";
}

export const FILTERS: FilterDef<ReadingGapRow>[] = [
  { key: "progress", label: "Progress", kind: "value", of: progress, show: (v) => PROGRESS[v] ?? v, phrase: (v) => PROGRESS[v] ?? v },
  { key: "subtype", label: "Subtype", kind: "value", of: (r) => r.subtype ?? list.NO_SUBTYPE },
  { key: "status", label: "Status", kind: "value", of: (r) => r.status ?? list.NO_SUBTYPE },
];

export const readFilter = (params: URLSearchParams): Filter => list.readFilter(FILTERS, params);
export const applyFilter = (rows: ReadingGapRow[], f: Filter): ReadingGapRow[] => list.applyFilter(FILTERS, rows, f);
