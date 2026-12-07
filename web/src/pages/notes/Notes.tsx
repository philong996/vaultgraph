import { useMemo } from "react";
import { Link, useSearchParams } from "react-router";
import { useNoteList } from "../../api/hooks";
import { type Column, DataTable } from "../../components/DataTable";
import { NoteLink } from "../../components/NoteLink";
import { QueryState } from "../../components/QueryState";
import { noteName } from "../../names";
import { applyFilter, describe, FILTERS, matches, type NoteFilter, type NoteRow, readFilter } from "../../noteFilters";

const columns: Column<NoteRow>[] = [
  { key: "path", label: "Note", value: (r) => noteName(r.path), render: (r) => <NoteLink path={r.path} label={r.label} /> },
  { key: "label", label: "Type", value: (r) => r.label, nowrap: true },
  { key: "subtype", label: "Subtype", value: (r) => r.subtype, nowrap: true },
  { key: "words", label: "Words", value: (r) => r.words, numeric: true },
  { key: "in", label: "In", value: (r) => r.links_in, numeric: true },
  { key: "out", label: "Out", value: (r) => r.links_out, numeric: true },
  { key: "typed", label: "Typed", value: (r) => r.typed, numeric: true },
  { key: "unresolved", label: "Unresolved", value: (r) => r.unresolved, numeric: true },
  { key: "chunks", label: "Chunks", value: (r) => r.chunks, numeric: true },
  {
    key: "mtime",
    label: "Modified",
    value: (r) => r.mtime ?? "",
    render: (r) => (r.mtime ? new Date(r.mtime).toLocaleDateString() : ""),
    filterable: false,
    nowrap: true,
  },
];

// The options of a value filter, with counts, among the notes the other filters keep,
// so picking a type narrows the subtypes to that type's. The filters that depend on
// this one are left out, so a set subtype does not hide the other types.
function options(rows: NoteRow[], f: NoteFilter, key: string): [string, number][] {
  const def = FILTERS.find((d) => d.key === key)!;
  const others: NoteFilter = { ...f, [key]: undefined };
  for (const k of def.clears ?? []) others[k] = undefined;
  const counts = new Map<string, number>();
  for (const r of rows) {
    if (!matches(r, others)) continue;
    const v = def.of(r);
    for (const x of Array.isArray(v) ? v : [v as string]) if (x) counts.set(x, (counts.get(x) ?? 0) + 1);
  }
  return [...counts].sort((a, b) => a[0].localeCompare(b[0]));
}

function Filters({ rows, f }: { rows: NoteRow[]; f: NoteFilter }) {
  const [, setParams] = useSearchParams();
  const set = (key: string, value: string) =>
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      if (value) next.set(key, value);
      else next.delete(key);
      // A subtype belongs to a type: changing the type clears it.
      for (const k of FILTERS.find((d) => d.key === key)?.clears ?? []) next.delete(k);
      return next;
    });
  const clear = () =>
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      for (const d of FILTERS) next.delete(d.key);
      return next;
    });
  const active = FILTERS.some((d) => f[d.key]);
  return (
    <div className="note-filters" role="group" aria-label="Filters">
      {FILTERS.map((d) => (
        <label key={d.key} className={`note-filter${f[d.key] ? " on" : ""}`}>
          <span>{d.label}</span>
          <select value={f[d.key] ?? ""} onChange={(e) => set(d.key, e.target.value)}>
            <option value="">Any</option>
            {d.kind === "yesno" ? (
              <>
                <option value="yes">Yes</option>
                <option value="no">No</option>
              </>
            ) : (
              options(rows, f, d.key).map(([v, n]) => (
                <option key={v} value={v}>
                  {v} ({n})
                </option>
              ))
            )}
            {/* Keep a value from the URL selectable even when no note has it. */}
            {d.kind === "value" && f[d.key] && !options(rows, f, d.key).some(([v]) => v === f[d.key]) ? (
              <option value={f[d.key]}>{f[d.key]} (0)</option>
            ) : null}
          </select>
        </label>
      ))}
      {active ? (
        <button type="button" className="link-button" onClick={clear}>
          Clear filters
        </button>
      ) : null}
    </div>
  );
}

// Every note, narrowed by the filters in the URL. Graph health links here per type,
// subtype, and total; any page can link to a slice with notesUrl().
export function Notes() {
  const q = useNoteList();
  const [params] = useSearchParams();
  const f = readFilter(params);
  const title = describe(f);
  return (
    <section>
      <nav className="breadcrumb" aria-label="Breadcrumb">
        <Link to="/health">Graph health</Link>
      </nav>
      <h1>Notes: {title}</h1>
      <p className="lede">
        Every note with its type, size, and links. Narrow it with the filters, then sort a column or filter by name. In and Out count the
        notes linked to and from; Typed counts the edges other than plain links.
      </p>
      <QueryState query={q}>
        {(rows) => <NotesTable rows={rows} f={f} />}
      </QueryState>
    </section>
  );
}

function NotesTable({ rows, f }: { rows: NoteRow[]; f: NoteFilter }) {
  const fkey = JSON.stringify(f);
  // f is a new object each render; its JSON is what changes.
  const shown = useMemo(() => applyFilter(rows, f), [rows, fkey]);
  return (
    <>
      <Filters rows={rows} f={f} />
      <DataTable rows={shown} columns={columns} rowKey={(r) => r.path} caption="Notes" empty="No notes match these filters." />
    </>
  );
}
