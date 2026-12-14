import { Link } from "react-router";
import type { S } from "../../api/client";
import { useHierarchyIndex } from "../../api/hooks";
import { type Column, DataTable } from "../../components/DataTable";
import { HierarchySearch } from "../../components/HierarchySearch";
import { QueryState } from "../../components/QueryState";
import { RelationTag } from "../../components/RelationTag";
import { focusUrl } from "../../hierarchy";
import { noteName } from "../../names";

const PAGE_SIZE = 50;

type Row = S["TreeRow"];

// The rows come largest first; a click on a column header sorts by that column.
const columns: Column<Row>[] = [
  { key: "root", label: "Root note", value: (t) => noteName(t.root), render: (t) => <Link to={focusUrl(t.root)}>{noteName(t.root)}</Link> },
  {
    key: "relations",
    label: "Relations",
    value: (t) => t.relations.join(", "),
    render: (t) => (
      <span className="rel-list">
        {t.relations.map((r) => (
          <RelationTag key={r} relation={r} />
        ))}
      </span>
    ),
  },
  { key: "size", label: "Notes", value: (t) => t.size, numeric: true },
  { key: "depth", label: "Depth", value: (t) => t.depth, numeric: true },
  {
    key: "changed",
    label: "Changed",
    value: (t) => (t.changed ? Date.parse(t.changed) : 0),
    render: (t) => (t.changed ? t.changed.slice(0, 10) : ""),
    numeric: true,
  },
  {
    key: "focus",
    label: "Focus",
    value: () => "",
    sortable: false,
    filterable: false,
    render: (t) => (
      <Link to={focusUrl(t.root)} aria-label={`Focus on ${noteName(t.root)}`}>
        Focus →
      </Link>
    ),
  },
];

function relationList(relations: string[]): string {
  if (relations.length < 2) return relations.join("");
  return `${relations.slice(0, -1).join(", ")} and ${relations[relations.length - 1]}`;
}

export function Cycles({ cycles }: { cycles: string[][] }) {
  return (
    <ul className="cycle-list">
      {cycles.map((c) => (
        <li key={c.join("|")} className="inline-list path-chain">
          {[...c, c[0]].map((p, i) => (
            <Link key={`${p}-${i}`} to={focusUrl(p)}>
              {noteName(p)}
            </Link>
          ))}
        </li>
      ))}
    </ul>
  );
}

// The Hierarchy tab: one row per tree, never expanded; search a note to see it in focus.
export function HierarchyIndex() {
  const q = useHierarchyIndex();
  return (
    <section className="hierarchy">
      <QueryState query={q}>
        {(h) => (
          <>
            <p className="lede">
              {h.trees.length} {h.trees.length === 1 ? "tree" : "trees"} of {relationList(h.relations)} relations. Pick a tree
              or search a note to see it in focus.
            </p>
            <div className={h.cycles.length ? "status-line warn" : "status-line"} role="status" aria-label="Cycles">
              <span className="status-dot" aria-hidden="true" />
              {h.cycles.length === 0 ? (
                <span>
                  <strong>0 cycles</strong> <span className="muted">· every tree has a clear root</span>
                </span>
              ) : (
                <div>
                  <strong>
                    {h.cycles.length} {h.cycles.length === 1 ? "cycle" : "cycles"}
                  </strong>{" "}
                  <span className="muted">· these notes have no root above them, so they can't be drawn as a tree</span>
                  <Cycles cycles={h.cycles} />
                </div>
              )}
            </div>
            <div className="hierarchy-toolbar">
              <HierarchySearch label="Find a note to focus on…" />
            </div>
            <DataTable
              rows={h.trees}
              columns={columns}
              rowKey={(t) => t.root}
              pageSize={PAGE_SIZE}
              caption="Trees"
              empty={`No ${relationList(h.relations)} relations yet.`}
            />
          </>
        )}
      </QueryState>
    </section>
  );
}
