import { Suspense, lazy, useMemo } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";
import type { S } from "../../api/client";
import { useCompass, useHealth, useHierarchy, useMostWanted, useNeighbourhood, useNote, useNoteBlocks } from "../../api/hooks";
import { Compass } from "../../components/Compass";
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

// The note's relations as a compass, with links to its edges on the Edges page.
function RelationsPanel({ n, wanted }: { n: S["NoteDetail"]; wanted: (target: string) => number | undefined }) {
  const q = useCompass(n.path);
  const total = (groups: S["EdgeGroup"][]) => groups.reduce((sum, g) => sum + g.notes.length, 0);
  const out = total(n.out_edges);
  const inn = total(n.in_edges);
  return (
    <Panel
      title="Relations"
      className="relations-panel"
      actions={
        <>
          {out ? <Link to={edgesUrl({ from: n.path })}>All {out} out</Link> : null}
          {inn ? <Link to={edgesUrl({ to: n.path })}>All {inn} in</Link> : null}
        </>
      }
    >
      <QueryState query={q}>{(c) => <Compass c={c} wanted={wanted} />}</QueryState>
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

            <RelationsPanel n={n} wanted={(t) => wantedCount.get(fold(t))} />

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
