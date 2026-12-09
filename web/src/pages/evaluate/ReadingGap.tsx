import { useSearchParams } from "react-router";
import type { S } from "../../api/client";
import { useReadingGap } from "../../api/hooks";
import { type Column, DataTable } from "../../components/DataTable";
import { FilterBar } from "../../components/FilterBar";
import { NoteLink } from "../../components/NoteLink";
import { QueryState } from "../../components/QueryState";
import { noteName } from "../../names";
import { applyFilter, FILTERS, readFilter } from "../../readingGapFilters";
import { BlocksEvaluation, EvaluateBlocksButton } from "./BlocksEvaluation";
import { BlocksReview, ReviewButton } from "./BlocksReview";

type Row = S["ReadingGapRow"];

const PAGE_SIZE = 50;

const columns: Column<Row>[] = [
  { key: "path", label: "Literature note", value: (r) => noteName(r.path), render: (r) => <NoteLink path={r.path} label="Literature" /> },
  { key: "subtype", label: "Subtype", value: (r) => r.subtype, nowrap: true },
  { key: "status", label: "Status", value: (r) => r.status, nowrap: true },
  { key: "words", label: "Words", value: (r) => r.words, numeric: true },
  { key: "blocks", label: "Blocks", value: (r) => r.blocks, numeric: true, render: (r) => <ReviewButton row={r} /> },
  { key: "linked", label: "Linked", value: (r) => r.linked_blocks, numeric: true },
];

export function ReadingGap() {
  const q = useReadingGap();
  const [params] = useSearchParams();
  const f = readFilter(params);
  return (
    <section>
      <p className="lede">
        Literature notes not yet turned into your own ideas, and every Literature note with Content to review: open its
        blocks to see each beside the Evergreen notes that already hold it.
      </p>
      <QueryState query={q}>
        {(rows) => (
          <>
            <FilterBar defs={FILTERS} rows={rows} f={f} />
            <DataTable
              rows={applyFilter(rows, f)}
              columns={columns}
              rowKey={(r) => r.path}
              empty={rows.length ? "No notes match these filters." : "Every Literature note links to an Evergreen note."}
              controls={<EvaluateBlocksButton />}
              pageSize={PAGE_SIZE}
            />
          </>
        )}
      </QueryState>
      <BlocksEvaluation />
      <BlocksReview />
    </section>
  );
}
