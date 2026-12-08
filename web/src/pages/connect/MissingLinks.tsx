import { useMemo } from "react";
import { useSearchParams } from "react-router";
import { useMissingLinks } from "../../api/hooks";
import { type Column, DataTable } from "../../components/DataTable";
import { FilterBar } from "../../components/FilterBar";
import { NoteLink } from "../../components/NoteLink";
import { NoIndexOr } from "../../components/NoIndex";
import type { Filter } from "../../listFilters";
import { applyFilter, describe, FILTERS, type MissingLinkRow, readFilter } from "../../missingLinkFilters";
import { noteName } from "../../names";
import { EvaluateButton, Evaluation } from "./Evaluation";
import { DetailsButton, PairDetail } from "./PairDetail";

function Side({ path, label, heading }: { path: string; label?: string | null; heading: string }) {
  return (
    <>
      <NoteLink path={path} label={label} />
      {heading ? <div className="muted small">{heading}</div> : null}
    </>
  );
}

const columns: Column<MissingLinkRow>[] = [
  { key: "rank", label: "#", value: (r) => r.rank, numeric: true },
  {
    key: "a",
    label: "Note A",
    value: (r) => `${noteName(r.a)} ${r.a_heading}`,
    render: (r) => <Side path={r.a} label={r.a_label} heading={r.a_heading} />,
  },
  {
    key: "b",
    label: "Note B",
    value: (r) => `${noteName(r.b)} ${r.b_heading}`,
    render: (r) => <Side path={r.b} label={r.b_label} heading={r.b_heading} />,
  },
  {
    key: "score",
    label: "Score",
    value: (r) => r.score,
    numeric: true,
    render: (r) => (
      <>
        {r.score.toFixed(3)}
        {r.possible_duplicate ? <span className="badge duplicate" title="The two notes are nearly the same text">duplicate?</span> : null}
      </>
    ),
  },
  {
    key: "details",
    label: "Chunks",
    value: () => "",
    filterable: false,
    render: (r) => <DetailsButton a={r.a} b={r.b} />,
  },
];

const PAGE_SIZE = 50;

// Unlinked pairs of notes whose chunks are close, best first. Read-only: the line to paste is in Details.
export function MissingLinks() {
  const q = useMissingLinks();
  const [params] = useSearchParams();
  const f = readFilter(params);
  const heading = describe(f);
  return (
    <section>
      <p className="lede">
        Notes whose text is close but which have no link either way, best first{heading ? ` (${heading})` : ""}. The score only ranks
        pairs; Details shows the chunks behind it, what else is near them, and the line to paste to link them.{" "}
        <EvaluateButton />
      </p>
      {q.isPending ? <p className="muted loading">Loading…</p> : null}
      {q.isError ? <NoIndexOr error={q.error} /> : null}
      {q.data ? <MissingLinksTable rows={q.data} f={f} /> : null}
      <PairDetail />
      <Evaluation />
    </section>
  );
}

function MissingLinksTable({ rows, f }: { rows: MissingLinkRow[]; f: Filter }) {
  const fkey = JSON.stringify(f);
  // f is a new object each render; its JSON is what changes.
  const shown = useMemo(() => applyFilter(rows, f), [rows, fkey]);
  return (
    <>
      <FilterBar defs={FILTERS} rows={rows} f={f} />
      <DataTable
        rows={shown}
        columns={columns}
        rowKey={(r) => `${r.a}|${r.b}`}
        caption="Suggested links"
        empty="No suggested links match these filters."
        pageSize={PAGE_SIZE}
      />
    </>
  );
}
