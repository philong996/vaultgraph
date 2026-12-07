import { useMemo } from "react";
import { Link, useSearchParams } from "react-router";
import { useEdgeList } from "../../api/hooks";
import { type Column, DataTable } from "../../components/DataTable";
import { FilterBar } from "../../components/FilterBar";
import { NoteLink } from "../../components/NoteLink";
import { QueryState } from "../../components/QueryState";
import { applyFilter, describe, type EdgeFilter, type EdgeRow, FILTERS, readFilter } from "../../edgeFilters";
import { noteName, relationName } from "../../names";

const EVIDENCE = 120;

// A LINKS_TO's sections, the text before the first heading named as such.
const where = (r: EdgeRow): string =>
  r.kind === "frontmatter" ? "frontmatter" : r.sections.map((s) => s || "top of note").join(" · ");

const columns: Column<EdgeRow>[] = [
  { key: "from", label: "From", value: (r) => noteName(r.source), render: (r) => <NoteLink path={r.source} label={r.source_label} /> },
  {
    key: "relation",
    label: "Relation",
    value: (r) => relationName(r.type),
    render: (r) => (
      <span className={`relation-name kind-${r.kind}`}>
        {relationName(r.type)}
        {r.field ? <span className="muted"> · {r.field}</span> : null}
      </span>
    ),
    nowrap: true,
  },
  { key: "to", label: "To", value: (r) => noteName(r.target), render: (r) => <NoteLink path={r.target} label={r.target_label} /> },
  { key: "where", label: "Where", value: where },
  {
    key: "evidence",
    label: "Evidence",
    value: (r) => r.evidence ?? "",
    render: (r) =>
      r.evidence ? (
        <span title={r.evidence}>{r.evidence.length > EVIDENCE ? `${r.evidence.slice(0, EVIDENCE - 1)}…` : r.evidence}</span>
      ) : null,
  },
];

// Every note-to-note edge, narrowed by the filters in the URL. Graph health, the note
// page, and the Notes page link here; any page can link to a slice with edgesUrl().
export function Edges() {
  const q = useEdgeList();
  const [params] = useSearchParams();
  const f = readFilter(params);
  return (
    <section>
      <nav className="breadcrumb" aria-label="Breadcrumb">
        <Link to="/health">Graph health</Link>
      </nav>
      <h1>Edges: {describe(f)}</h1>
      <p className="lede">
        Every edge between two notes: the note it comes from, the relation, and the note it points to. A typed relation also brings a
        plain link between the same notes; set Kind to Plain link and Also typed to No for the links not typed yet.
      </p>
      <QueryState query={q}>{(rows) => <EdgesTable rows={rows} f={f} />}</QueryState>
    </section>
  );
}

function EdgesTable({ rows, f }: { rows: EdgeRow[]; f: EdgeFilter }) {
  const fkey = JSON.stringify(f);
  // f is a new object each render; its JSON is what changes.
  const shown = useMemo(() => applyFilter(rows, f), [rows, fkey]);
  return (
    <>
      <FilterBar defs={FILTERS} rows={rows} f={f} />
      <DataTable
        rows={shown}
        columns={columns}
        rowKey={(r) => `${r.source}|${r.type}|${r.target}`}
        caption="Edges"
        empty="No edges match these filters."
      />
    </>
  );
}
