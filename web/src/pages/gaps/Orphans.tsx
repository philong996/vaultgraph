import type { S } from "../../api/client";
import { useOrphans } from "../../api/hooks";
import { type Column, DataTable } from "../../components/DataTable";
import { NoteLink } from "../../components/NoteLink";
import { QueryState } from "../../components/QueryState";
import { Toggle, useFlag } from "../../components/Toggle";
import { noteName } from "../../names";

type Row = S["OrphanRow"];

const columns: Column<Row>[] = [
  { key: "path", label: "Note", value: (r) => noteName(r.path), render: (r) => <NoteLink path={r.path} label={r.label} /> },
  { key: "label", label: "Type", value: (r) => r.label, nowrap: true },
  { key: "subtype", label: "Subtype", value: (r) => r.subtype, nowrap: true },
  { key: "words", label: "Words", value: (r) => r.words, numeric: true },
];

export function Orphans() {
  const q = useOrphans();
  const [showEmpty, setShowEmpty] = useFlag("empty");
  return (
    <section>
      <p className="lede">Notes with no edge to or from another note, the most words first.</p>
      <QueryState query={q}>
        {(rows) => {
          const empty = rows.filter((r) => r.empty).length;
          return (
            <DataTable
              rows={showEmpty ? rows : rows.filter((r) => !r.empty)}
              columns={columns}
              rowKey={(r) => r.path}
              empty="No orphans: every note is connected."
              controls={<Toggle label={`Show empty notes (${empty})`} on={showEmpty} onChange={setShowEmpty} />}
            />
          );
        }}
      </QueryState>
    </section>
  );
}
