import type { S } from "../../api/client";
import { useReadingGap } from "../../api/hooks";
import { type Column, DataTable } from "../../components/DataTable";
import { NoteLink } from "../../components/NoteLink";
import { QueryState } from "../../components/QueryState";
import { Toggle, useFlag } from "../../components/Toggle";
import { noteName } from "../../names";

type Row = S["ReadingGapRow"];

const columns: Column<Row>[] = [
  { key: "path", label: "Literature note", value: (r) => noteName(r.path), render: (r) => <NoteLink path={r.path} label="Literature" /> },
  { key: "subtype", label: "Subtype", value: (r) => r.subtype, nowrap: true },
  { key: "status", label: "Status", value: (r) => r.status, nowrap: true },
  { key: "words", label: "Words", value: (r) => r.words, numeric: true },
];

export function ReadingGap() {
  const q = useReadingGap();
  const [showEmpty, setShowEmpty] = useFlag("empty");
  return (
    <section>
      <p className="lede">Literature notes with no linked Evergreen note: read, but not yet turned into your own ideas.</p>
      <QueryState query={q}>
        {(rows) => {
          const empty = rows.filter((r) => r.empty).length;
          return (
            <DataTable
              rows={showEmpty ? rows : rows.filter((r) => !r.empty)}
              columns={columns}
              rowKey={(r) => r.path}
              empty="Every Literature note links to an Evergreen note."
              controls={<Toggle label={`Show not started (${empty})`} on={showEmpty} onChange={setShowEmpty} />}
            />
          );
        }}
      </QueryState>
    </section>
  );
}
