// The Edges page's filters, over listFilters.ts. Any page can link to a slice of the
// edges with edgesUrl() ("/edges?type=belong-to", "/edges?from=<path>").
import type { S } from "./api/client";
import * as list from "./listFilters";
import type { Filter, FilterDef } from "./listFilters";
import { noteName, relationName } from "./names";

export type EdgeRow = S["EdgeRow"];
export type EdgeFilter = Filter;

const KIND: Record<string, string> = { link: "Plain link", relation: "Typed relation", frontmatter: "Frontmatter" };
const ORIGIN: Record<string, string> = { body: "Body", frontmatter: "Frontmatter", both: "Body and frontmatter" };

export const FILTERS: FilterDef<EdgeRow>[] = [
  { key: "type", label: "Relation", kind: "value", of: (r) => relationName(r.type) },
  { key: "kind", label: "Kind", kind: "value", of: (r) => r.kind, show: (v) => KIND[v] ?? v, phrase: (v) => (KIND[v] ?? v).toLowerCase() },
  { key: "from_label", label: "From type", kind: "value", of: (r) => r.source_label ?? "", phrase: (v) => `from ${v}`, clears: ["from_subtype"] },
  { key: "from_subtype", label: "From subtype", kind: "value", of: (r) => r.source_subtype ?? list.NO_SUBTYPE, phrase: (v) => `from ${v}` },
  { key: "to_label", label: "To type", kind: "value", of: (r) => r.target_label ?? "", phrase: (v) => `to ${v}`, clears: ["to_subtype"] },
  { key: "to_subtype", label: "To subtype", kind: "value", of: (r) => r.target_subtype ?? list.NO_SUBTYPE, phrase: (v) => `to ${v}` },
  { key: "origin", label: "Written in", kind: "value", of: (r) => r.origin, show: (v) => ORIGIN[v] ?? v, phrase: (v) => `in ${(ORIGIN[v] ?? v).toLowerCase()}` },
  // Only plain links answer this: other edges give null, which matches neither yes nor no.
  { key: "typed", label: "Also typed", kind: "yesno", of: (r) => r.typed_pair ?? null, yes: "also typed", no: "not typed" },
  { key: "from", label: "From", kind: "note", of: (r) => r.source, phrase: (v) => `from ${noteName(v)}` },
  { key: "to", label: "To", kind: "note", of: (r) => r.target, phrase: (v) => `to ${noteName(v)}` },
  { key: "note", label: "Note", kind: "note", of: (r) => [r.source, r.target], phrase: (v) => `of ${noteName(v)}` },
];

export const readFilter = (params: URLSearchParams): EdgeFilter => list.readFilter(FILTERS, params);
export const applyFilter = (rows: EdgeRow[], f: EdgeFilter): EdgeRow[] => list.applyFilter(FILTERS, rows, f);
export const describe = (f: EdgeFilter): string => list.describe(FILTERS, f, "All edges");
export const edgesUrl = (f: EdgeFilter = {}): string => list.listUrl("/edges", FILTERS, f);
