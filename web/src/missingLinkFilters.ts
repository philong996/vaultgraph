// The Suggested links tab's filters, over listFilters.ts. Any page can link to a slice
// with missingLinksUrl() ("/connect/missing-links?note=<path>").
import type { S } from "./api/client";
import * as list from "./listFilters";
import type { Filter, FilterDef } from "./listFilters";
import { noteName } from "./names";

export type MissingLinkRow = S["MissingLink"];

const labels = (r: MissingLinkRow): string[] => [r.a_label ?? "", r.b_label ?? ""].filter(Boolean);

export const FILTERS: FilterDef<MissingLinkRow>[] = [
  { key: "label", label: "Type", kind: "value", of: labels, phrase: (v) => `with ${v}` },
  {
    key: "pair",
    label: "Pair of types",
    kind: "value",
    of: (r) => [r.a_label ?? "?", r.b_label ?? "?"].sort().join("–"),
  },
  {
    key: "subtype",
    label: "Subtype",
    kind: "value",
    of: (r) => [r.a_subtype ?? list.NO_SUBTYPE, r.b_subtype ?? list.NO_SUBTYPE],
    phrase: (v) => `with ${v}`,
  },
  { key: "duplicate", label: "Possible duplicate", kind: "yesno", of: (r) => r.possible_duplicate, yes: "possible duplicates", no: "not duplicates" },
  // A note at either end: which note is A and which is B carries no meaning (A is the smaller path).
  { key: "note", label: "Note", kind: "note", pick: true, of: (r) => [r.a, r.b], phrase: (v) => `of ${noteName(v)}` },
];

export const readFilter = (params: URLSearchParams): Filter => list.readFilter(FILTERS, params);
export const applyFilter = (rows: MissingLinkRow[], f: Filter): MissingLinkRow[] => list.applyFilter(FILTERS, rows, f);
export const describe = (f: Filter): string => list.describe(FILTERS, f, "");
export const missingLinksUrl = (f: Filter = {}): string => list.listUrl("/connect/missing-links", FILTERS, f);
