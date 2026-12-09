import { Suspense, lazy, useMemo } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";
import type { S } from "../../api/client";
import { useHealth, useHierarchy, useMostWanted, useNeighbourhood, useNote, useNoteBlocks } from "../../api/hooks";
import { NoteLink, type FromState } from "../../components/NoteLink";
import { NoteSearchBox } from "../../components/NoteSearchBox";
import { Panel } from "../../components/Panel";
import { LABELS, LabelMark } from "../../components/LabelMark";
import { ErrorBox, QueryState } from "../../components/QueryState";
import { edgesUrl } from "../../edgeFilters";
import { fold, noteName, obsidianUrl, relationName } from "../../names";
import { PairDetail } from "../connect/PairDetail";
import { reviewUrl } from "../evaluate/BlocksReview";
import { relationshipUrl } from "../understand/Relationship";
import { SimilarNotes } from "./SimilarNotes";

const GraphView = lazy(() => import("../../components/GraphView").then((m) => ({ default: m.GraphView })));

function Value({ v }: { v: unknown }) {
  if (Array.isArray(v)) return <>{v.join(", ")}</>;
  const s = String(v);
  if (/^https?:\/\//.test(s)) return <a href={s} target="_blank" rel="noreferrer">{s}</a>;
  return <>{s}</>;
}

// `all`: the Edges page with this note's edges on this side, as a table.
function EdgeColumn({ title, groups, empty, all }: { title: string; groups: S["EdgeGroup"][]; empty: string; all: string }) {
  const total = groups.reduce((n, g) => n + g.notes.length, 0);
  return (
    <Panel
      title={title}
      count={total}
      actions={total ? <Link to={all}>All {total} {title.toLowerCase()}</Link> : undefined}
      flush
      className="edge-panel"
    >
      {groups.length === 0 ? <p className="muted panel-pad">{empty}</p> : null}
      {groups.map((g) => (
        <div key={g.type} className="edge-group">
          <h3 className={g.type === "LINKS_TO" ? "edge-type plain" : "edge-type"}>
            {relationName(g.type)} <span className="count">{g.notes.length}</span>
          </h3>
          <ul className="rows">
            {g.notes.map((n) => (
              <li key={n.path}>
                <NoteLink path={n.path} label={n.label} />
                {n.count && n.count > 1 ? <span className="muted"> ×{n.count}</span> : null}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </Panel>
  );
}

function HierarchyPanel({ path }: { path: string }) {
  const h = useHierarchy(path);
  const edges = h.data?.edges ?? [];
  const parents = edges.filter((e) => e.child === path);
  const children = edges.filter((e) => e.parent === path);
  // Ancestors up to the root, along the first parent at each step.
  const ancestors = useMemo(() => {
    const up = new Map<string, string>();
    for (const root of h.data?.roots ?? []) {
      const walk = (n: S["TreeNode"]) => n.children.forEach((c) => (up.has(c.path) || up.set(c.path, n.path), walk(c)));
      walk(root);
    }
    const chain: string[] = [];
    let cur = up.get(path);
    while (cur && !chain.includes(cur) && chain.length < 10) {
      chain.unshift(cur);
      cur = up.get(cur);
    }
    return chain;
  }, [h.data, path]);
  if (!parents.length && !children.length) return null;
  return (
    <Panel title="Hierarchy">
      {ancestors.length ? (
        <p className="inline-list path-chain">
          {ancestors.map((a) => <NoteLink key={a} path={a} showLabel={false} />)}
          <strong>{noteName(path)}</strong>
        </p>
      ) : null}
      {children.length ? (
        <ul className="plain-list rows">
          {children.map((c) => (
            <li key={`${c.child}-${c.relation}`}>
              <NoteLink path={c.child} showLabel={false} /> <span className="relation">{relationName(c.relation)}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </Panel>
  );
}

// What the node colours mean, as the same tags the note names carry.
function GraphKey() {
  return (
    <ul className="graph-key" aria-label="Note types">
      {LABELS.map((l) => (
        <li key={l}>
          <LabelMark label={l} hidden /> {l}
        </li>
      ))}
    </ul>
  );
}

function Neighbourhood({ path }: { path: string }) {
  const [params, setParams] = useSearchParams();
  const hops = params.get("hops") === "2" ? 2 : 1;
  const q = useNeighbourhood(path, hops);
  const navigate = useNavigate();
  return (
    <Panel
      title="Neighbourhood"
      flush
      actions={
        <>
        <div className="segmented" role="group" aria-label="Distance">
          {[1, 2].map((n) => (
            <button
              key={n}
              type="button"
              aria-pressed={hops === n}
              onClick={() =>
                setParams((prev) => {
                  const next = new URLSearchParams(prev);
                  if (n === 2) next.set("hops", "2");
                  else next.delete("hops");
                  return next;
                }, { replace: true })
              }
            >
              {n === 1 ? "1 hop" : "2 hops"}
            </button>
          ))}
        </div>
        {q.data ? (
          <span className="muted">
            {q.data.nodes.length} notes, {q.data.edges.length} edges
            {q.data.truncated ? "; cut to the best-connected notes" : ""}
          </span>
        ) : null}
        <NoteSearchBox label="How is this related to…" className="related-box" onPick={(n) => navigate(relationshipUrl(path, n.path))} />
        </>
      }
    >
      <QueryState query={q}>
        {(g) =>
          g.nodes.length < 2 ? (
            <p className="muted panel-pad">This note has no edges to other notes.</p>
          ) : (
            <>
              <Suspense fallback={<p className="muted loading">Drawing…</p>}>
                <GraphView graph={g} />
              </Suspense>
              <GraphKey />
            </>
          )
        }
      </QueryState>
    </Panel>
  );
}

// For a note whose blocks are matched (Literature): a link to review them on Reading gap.
function ReviewBlocksLink({ path }: { path: string }) {
  const q = useNoteBlocks(path);
  const n = q.data?.applies ? q.data.blocks.length : 0;
  return n ? <Link to={reviewUrl(path)}>Review {n} blocks</Link> : null;
}

export function Note() {
  const [params] = useSearchParams();
  const path = params.get("path") ?? "";
  const location = useLocation();
  const from = (location.state as FromState | null)?.from;
  const note = useNote(path);
  const health = useHealth();
  const wanted = useMostWanted();
  const wantedCount = useMemo(() => new Map((wanted.data ?? []).map((w) => [fold(w.target), w.notes])), [wanted.data]);

  if (!path) return <ErrorBox error={new Error("No note given: open a note from a table, search, or the go-to-note box.")} />;

  return (
    <div className="note-page">
      <nav className="breadcrumb" aria-label="Breadcrumb">
        {from ? <Link to={from.to}>{from.label}</Link> : <Link to="/">Home</Link>}
        <span aria-hidden="true"> › </span>
        <span aria-current="page">{noteName(path)}</span>
      </nav>
      <QueryState query={note}>
        {(n) => (
          <>
            <header className="note-head">
              <h1>{n.title}</h1>
              <p className="note-meta">
                {n.label ? <span className={`badge label-${n.label.toLowerCase()}`}>{n.label}{n.subtype ? ` / ${n.subtype}` : ""}</span> : null}
                <span>{n.word_count} words</span>
                <span>{n.chunks} chunks</span>
                {n.mtime ? <span>edited {new Date(n.mtime).toLocaleDateString()}</span> : null}
                {health.data ? <a href={obsidianUrl(health.data.vault_name, n.path)}>Open in Obsidian</a> : null}
                <ReviewBlocksLink path={n.path} />
              </p>
              <p className="path">{n.path}</p>
              {n.is_empty ? <p className="notice">This note has no content yet in its kept sections.</p> : null}
            </header>

            {n.aliases.length || n.tags.length || Object.keys(n.properties).length ? (
              <Panel title="Properties" flush>
              <dl className="facts properties">
                {n.aliases.length ? <div><dt>Aliases</dt><dd>{n.aliases.join(", ")}</dd></div> : null}
                {n.tags.length ? <div><dt>Tags</dt><dd>{n.tags.join(", ")}</dd></div> : null}
                {Object.entries(n.properties).map(([k, v]) => (
                  <div key={k}><dt>{k.replace(/_/g, " ")}</dt><dd><Value v={v} /></dd></div>
                ))}
              </dl>
              </Panel>
            ) : null}

            <div className="columns two">
              <EdgeColumn title="Out" groups={n.out_edges} empty="Links to no other note." all={edgesUrl({ from: n.path })} />
              <EdgeColumn title="In" groups={n.in_edges} empty="No note links here." all={edgesUrl({ to: n.path })} />
            </div>

            {n.unresolved_targets.length ? (
              <Panel title="Links that don't exist" count={n.unresolved_targets.length} flush>
                <ul className="plain-list rows">
                  {n.unresolved_targets.map((t) => {
                    const c = wantedCount.get(fold(t));
                    return (
                      <li key={t}>
                        <span className="wanted">{t}</span>
                        {c && c > 1 ? <span className="muted"> wanted by {c} notes</span> : null}
                      </li>
                    );
                  })}
                </ul>
              </Panel>
            ) : null}

            <HierarchyPanel path={n.path} />
            <SimilarNotes path={n.path} />
            <PairDetail />
            <Neighbourhood path={n.path} />
          </>
        )}
      </QueryState>
    </div>
  );
}
