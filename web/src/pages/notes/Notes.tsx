import { useMemo } from "react";
import { Link, useSearchParams } from "react-router";
import { useNoteList } from "../../api/hooks";
import { type Column, DataTable } from "../../components/DataTable";
import { NoteLink } from "../../components/NoteLink";
import { FilterBar } from "../../components/FilterBar";
import { QueryState } from "../../components/QueryState";
import { noteName } from "../../names";
import { edgesUrl } from "../../edgeFilters";
import { applyFilter, describe, FILTERS, type NoteFilter, type NoteRow, readFilter } from "../../noteFilters";

const columns: Column<NoteRow>[] = [
  { key: "path", label: "Note", value: (r) => noteName(r.path), render: (r) => <NoteLink path={r.path} label={r.label} /> },
  { key: "label", label: "Type", value: (r) => r.label, nowrap: true },
  { key: "subtype", label: "Subtype", value: (r) => r.subtype, nowrap: true },
  { key: "words", label: "Words", value: (r) => r.words, numeric: true },
  {
    key: "in",
    label: "In",
    value: (r) => r.links_in,
    render: (r) => (r.links_in ? <Link to={edgesUrl({ to: r.path })} title="The edges into this note">{r.links_in}</Link> : 0),
    numeric: true,
  },
  {
    key: "out",
    label: "Out",
    value: (r) => r.links_out,
    render: (r) => (r.links_out ? <Link to={edgesUrl({ from: r.path })} title="The edges out of this note">{r.links_out}</Link> : 0),
    numeric: true,
  },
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
        notes linked to and from (click one for those edges: a note linked by a typed relation
        and its plain link counts once here, but is two edges); Typed counts the edges other than plain links.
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
      <FilterBar defs={FILTERS} rows={rows} f={f} />
      <DataTable rows={shown} columns={columns} rowKey={(r) => r.path} caption="Notes" empty="No notes match these filters." />
    </>
  );
}
