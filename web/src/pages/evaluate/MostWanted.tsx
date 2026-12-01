import { useState } from "react";
import type { S } from "../../api/client";
import { useMostWanted } from "../../api/hooks";
import { type Column, DataTable } from "../../components/DataTable";
import { NoteLink } from "../../components/NoteLink";
import { QueryState } from "../../components/QueryState";
import { noteName } from "../../names";

type Row = S["MostWantedRow"];

function Sources({ sources }: { sources: string[] }) {
  const [all, setAll] = useState(false);
  const shown = all ? sources : sources.slice(0, 3);
  return (
    <span className="inline-list">
      {shown.map((s) => (
        <NoteLink key={s} path={s} />
      ))}
      {sources.length > 3 ? (
        <button type="button" className="link-button" onClick={() => setAll(!all)}>
          {all ? "fewer" : `${sources.length - 3} more`}
        </button>
      ) : null}
    </span>
  );
}

const columns: Column<Row>[] = [
  { key: "target", label: "Note to write", value: (r) => r.target, render: (r) => <span className="wanted">{r.target}</span> },
  { key: "notes", label: "Linked from", value: (r) => r.notes, numeric: true },
  {
    key: "sources",
    label: "Notes that link to it",
    value: (r) => r.sources.map(noteName).join(" "),
    render: (r) => <Sources sources={r.sources} />,
  },
];

export function MostWanted() {
  const q = useMostWanted();
  return (
    <section>
      <p className="lede">Notes that don't exist yet, by how many notes link to them.</p>
      <QueryState query={q}>
        {(rows) => <DataTable rows={rows} columns={columns} rowKey={(r) => r.target} empty="Every link points to an existing note." />}
      </QueryState>
    </section>
  );
}
