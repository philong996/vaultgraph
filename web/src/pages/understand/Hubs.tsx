import type { S } from "../../api/client";
import { useHubs } from "../../api/hooks";
import { type Column, DataTable } from "../../components/DataTable";
import { NoteLink } from "../../components/NoteLink";
import { ErrorBox, QueryState } from "../../components/QueryState";
import { noteName } from "../../names";

type Row = S["HubRow"];

const columns: Column<Row>[] = [
  { key: "rank", label: "Rank", value: (r) => r.rank, numeric: true },
  { key: "path", label: "Note", value: (r) => noteName(r.path), render: (r) => <NoteLink path={r.path} label={r.label} /> },
  { key: "label", label: "Type", value: (r) => r.label, nowrap: true },
  { key: "score", label: "PageRank", value: (r) => r.score, render: (r) => r.score.toFixed(3), numeric: true },
  { key: "in_links", label: "Incoming links", value: (r) => r.in_links, numeric: true },
  { key: "reach_2", label: "Within 2 hops", value: (r) => r.reach_2, numeric: true },
  { key: "reach_3", label: "Within 3 hops", value: (r) => r.reach_3, numeric: true },
];

export function Hubs() {
  const q = useHubs(50);
  return (
    <section>
      <p className="lede">Your core ideas: the top 50 notes by PageRank over links, weighted by how often each link is written. The hop columns count the distinct notes that reach each one through a chain of up to 2 or 3 links.</p>
      <QueryState query={q}>
        {(h) =>
          h.error ? (
            <ErrorBox error={new Error(`${h.error}. Hub notes need the Graph Data Science plugin.`)} />
          ) : (
            <DataTable rows={h.rows} columns={columns} rowKey={(r) => r.path} empty="No links yet: run `vaultgraph sync`." />
          )
        }
      </QueryState>
    </section>
  );
}
