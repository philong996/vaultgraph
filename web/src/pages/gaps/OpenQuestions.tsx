import type { S } from "../../api/client";
import { useOpenQuestions } from "../../api/hooks";
import { type Column, DataTable } from "../../components/DataTable";
import { NoteLink } from "../../components/NoteLink";
import { QueryState } from "../../components/QueryState";
import { noteName } from "../../names";

type Row = S["OpenQuestionRow"];

const columns: Column<Row>[] = [
  { key: "path", label: "Question", value: (r) => noteName(r.path), render: (r) => <NoteLink path={r.path} label="Evergreen" /> },
  { key: "links", label: "Linked notes", value: (r) => r.links, numeric: true },
  { key: "words", label: "Words", value: (r) => r.words, numeric: true },
];

export function OpenQuestions() {
  const q = useOpenQuestions();
  return (
    <section>
      <p className="lede">Question notes with no linked argument or theory note yet.</p>
      <QueryState query={q}>
        {(rows) => <DataTable rows={rows} columns={columns} rowKey={(r) => r.path} empty="Every question has an answer note." />}
      </QueryState>
    </section>
  );
}
