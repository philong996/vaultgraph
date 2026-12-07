// The notes list's filters: which notes to show, kept in the URL so any page can
// link to a slice of the vault ("/notes?label=Literature&subtype=book").
// Each filter is a field of NoteRow; a new one is one entry in FILTERS.
import type { S } from "./api/client";

export type NoteRow = S["NoteRow"];

// The value graph health shows for a note with no subtype.
export const NO_SUBTYPE = "(none)";

type Kind = "value" | "yesno";

interface FilterDef {
  key: string; // URL parameter
  label: string; // shown on the control
  kind: Kind;
  // value: the row's value to match; yesno: whether the row is a "yes"
  of: (r: NoteRow) => string | boolean | string[];
  yes?: string; // how "yes" reads in a description ("empty")
  no?: string; // how "no" reads ("with content")
  clears?: string[]; // filters that depend on this one, cleared when it changes
}

export const FILTERS: FilterDef[] = [
  { key: "label", label: "Type", kind: "value", of: (r) => r.label ?? "", clears: ["subtype"] },
  { key: "subtype", label: "Subtype", kind: "value", of: (r) => r.subtype ?? NO_SUBTYPE },
  { key: "tag", label: "Tag", kind: "value", of: (r) => r.tags ?? [] },
  { key: "empty", label: "Empty", kind: "yesno", of: (r) => r.empty, yes: "empty", no: "with content" },
  { key: "linked", label: "Linked", kind: "yesno", of: (r) => r.links_in + r.links_out > 0, yes: "linked", no: "not linked to any note" },
  { key: "typed", label: "Typed relations", kind: "yesno", of: (r) => r.typed > 0, yes: "with typed relations", no: "without typed relations" },
  { key: "unresolved", label: "Unresolved links", kind: "yesno", of: (r) => r.unresolved > 0, yes: "with unresolved links", no: "without unresolved links" },
  { key: "embedded", label: "Embedded", kind: "yesno", of: (r) => r.chunks > 0, yes: "embedded", no: "not embedded" },
];

export type NoteFilter = Partial<Record<string, string>>;

export function readFilter(params: URLSearchParams): NoteFilter {
  const f: NoteFilter = {};
  for (const d of FILTERS) {
    const v = params.get(d.key);
    if (v && (d.kind === "value" || v === "yes" || v === "no")) f[d.key] = v;
  }
  return f;
}

export function matches(r: NoteRow, f: NoteFilter): boolean {
  return FILTERS.every((d) => {
    const want = f[d.key];
    if (!want) return true;
    const v = d.of(r);
    if (d.kind === "yesno") return v === (want === "yes");
    return Array.isArray(v) ? v.includes(want) : v === want;
  });
}

export function applyFilter(rows: NoteRow[], f: NoteFilter): NoteRow[] {
  return rows.filter((r) => matches(r, f));
}

// "Literature · book · empty", for the page heading; "All notes" without filters.
export function describe(f: NoteFilter): string {
  const parts = FILTERS.flatMap((d) => {
    const v = f[d.key];
    if (!v) return [];
    if (d.kind === "yesno") return [v === "yes" ? d.yes! : d.no!];
    if (d.key === "tag") return [`#${v}`];
    return [v];
  });
  return parts.length ? parts.join(" · ") : "All notes";
}

// A link to the notes list showing this slice.
export function notesUrl(f: NoteFilter = {}): string {
  const params = new URLSearchParams();
  for (const d of FILTERS) {
    const v = f[d.key];
    if (v) params.set(d.key, v);
  }
  const q = params.toString();
  return q ? `/notes?${q}` : "/notes";
}
