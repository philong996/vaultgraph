// The Notes page's filters, over listFilters.ts. Any page can link to a slice of the
// vault with notesUrl() ("/notes?label=Literature&subtype=book").
import type { S } from "./api/client";
import * as list from "./listFilters";
import type { Filter, FilterDef } from "./listFilters";

export type NoteRow = S["NoteRow"];
export type NoteFilter = Filter;
export { NO_SUBTYPE } from "./listFilters";

export const FILTERS: FilterDef<NoteRow>[] = [
  { key: "label", label: "Type", kind: "value", of: (r) => r.label ?? "", clears: ["subtype"] },
  { key: "subtype", label: "Subtype", kind: "value", of: (r) => r.subtype ?? list.NO_SUBTYPE },
  { key: "tag", label: "Tag", kind: "value", of: (r) => r.tags ?? [], phrase: (v) => `#${v}` },
  { key: "empty", label: "Empty", kind: "yesno", of: (r) => r.empty, yes: "empty", no: "with content" },
  { key: "linked", label: "Linked", kind: "yesno", of: (r) => r.links_in + r.links_out > 0, yes: "linked", no: "not linked to any note" },
  { key: "typed", label: "Typed relations", kind: "yesno", of: (r) => r.typed > 0, yes: "with typed relations", no: "without typed relations" },
  { key: "unresolved", label: "Unresolved links", kind: "yesno", of: (r) => r.unresolved > 0, yes: "with unresolved links", no: "without unresolved links" },
  { key: "embedded", label: "Embedded", kind: "yesno", of: (r) => r.chunks > 0, yes: "embedded", no: "not embedded" },
];

export const readFilter = (params: URLSearchParams): NoteFilter => list.readFilter(FILTERS, params);
export const matches = (r: NoteRow, f: NoteFilter): boolean => list.matches(FILTERS, r, f);
export const applyFilter = (rows: NoteRow[], f: NoteFilter): NoteRow[] => list.applyFilter(FILTERS, rows, f);
export const describe = (f: NoteFilter): string => list.describe(FILTERS, f, "All notes");
export const notesUrl = (f: NoteFilter = {}): string => list.listUrl("/notes", FILTERS, f);
