// Filters for a list page (Notes, Edges): which rows to show, kept in the URL so any
// page can link to a slice ("/notes?label=Literature", "/edges?type=belong-to").
// A page lists its filters as FilterDefs over its row type; a new filter is one entry.
import { noteName } from "./names";

// The value graph health shows for a note with no subtype.
export const NO_SUBTYPE = "(none)";

// value: a select of the values present; yesno: a Yes / No select;
// note: a note path, set by links rather than picked, shown as a removable chip.
export type FilterKind = "value" | "yesno" | "note";

export interface FilterDef<Row> {
  key: string; // URL parameter
  label: string; // shown on the control
  kind: FilterKind;
  // value and note: the row's value(s) to match; yesno: whether the row is a "yes".
  // A yesno filter given null matches neither yes nor no (the question does not apply).
  of: (r: Row) => string | boolean | null | string[];
  show?: (v: string) => string; // how a value reads in the select ("link" -> "Plain link")
  phrase?: (v: string) => string; // how a set filter reads in the heading ("from Evergreen")
  yes?: string; // how "yes" reads in the heading ("empty")
  no?: string; // how "no" reads ("with content")
  clears?: string[]; // filters that depend on this one, cleared when it changes
  pick?: boolean; // note: also offer a box to type a note into, not only links that set it
  order?: string[]; // value: the options in this order (ranges low to high), not alphabetical
  search?: boolean; // value: a box to type into, for a long list of values, instead of a select
  hidden?: boolean; // set elsewhere on the page (a chart), so no control here; still cleared by Clear filters
}

export type Filter = Partial<Record<string, string>>;

export function readFilter<Row>(defs: FilterDef<Row>[], params: URLSearchParams): Filter {
  const f: Filter = {};
  for (const d of defs) {
    const v = params.get(d.key);
    if (v && (d.kind !== "yesno" || v === "yes" || v === "no")) f[d.key] = v;
  }
  return f;
}

export function matches<Row>(defs: FilterDef<Row>[], r: Row, f: Filter): boolean {
  return defs.every((d) => {
    const want = f[d.key];
    if (!want) return true;
    const v = d.of(r);
    if (d.kind === "yesno") return v !== null && v === (want === "yes");
    return Array.isArray(v) ? v.includes(want) : v === want;
  });
}

export function applyFilter<Row>(defs: FilterDef<Row>[], rows: Row[], f: Filter): Row[] {
  return rows.filter((r) => matches(defs, r, f));
}

// "Literature · book · empty", for the page heading; `all` without filters.
export function describe<Row>(defs: FilterDef<Row>[], f: Filter, all: string): string {
  const parts = defs.flatMap((d) => {
    const v = f[d.key];
    if (!v) return [];
    if (d.kind === "yesno") return [v === "yes" ? d.yes! : d.no!];
    if (d.phrase) return [d.phrase(v)];
    if (d.kind === "note") return [noteName(v)];
    return [d.show ? d.show(v) : v];
  });
  return parts.length ? parts.join(" · ") : all;
}

// A link to a list page showing this slice.
export function listUrl<Row>(base: string, defs: FilterDef<Row>[], f: Filter = {}): string {
  const params = new URLSearchParams();
  for (const d of defs) {
    const v = f[d.key];
    if (v) params.set(d.key, v);
  }
  const q = params.toString();
  return q ? `${base}?${q}` : base;
}

// The options of a value filter, with counts, among the rows the other filters keep,
// so picking a type narrows the subtypes to that type's. The filters that depend on
// this one are left out, so a set subtype does not hide the other types.
export function options<Row>(defs: FilterDef<Row>[], rows: Row[], f: Filter, key: string): [string, number][] {
  const def = defs.find((d) => d.key === key)!;
  const others: Filter = { ...f, [key]: undefined };
  for (const k of def.clears ?? []) others[k] = undefined;
  const counts = new Map<string, number>();
  for (const r of rows) {
    if (!matches(defs, r, others)) continue;
    const v = def.of(r);
    for (const x of Array.isArray(v) ? v : [v]) if (typeof x === "string" && x) counts.set(x, (counts.get(x) ?? 0) + 1);
  }
  const at = (v: string) => def.order?.indexOf(v) ?? -1;
  return [...counts].sort((a, b) => (def.order ? at(a[0]) - at(b[0]) : a[0].localeCompare(b[0])));
}
