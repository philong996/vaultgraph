import { Suspense, lazy, useMemo, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";
import type { S } from "../../api/client";
import { useHealth, useLinkedNotes, useMostWanted, useNeighbourhood, useNote, useNoteBlocks } from "../../api/hooks";
import type { FromState } from "../../components/NoteLink";
import { NoteSearchBox } from "../../components/NoteSearchBox";
import { Panel } from "../../components/Panel";
import { LABELS, LabelMark } from "../../components/LabelMark";
import { ErrorBox, QueryState } from "../../components/QueryState";
import { fold, noteName, obsidianUrl } from "../../names";
import { PairDetail } from "../connect/PairDetail";
import { reviewUrl } from "../evaluate/BlocksReview";
import { relationshipUrl } from "../understand/Relationship";
import { HierarchyPanel } from "./HierarchyPanel";
import { LinkedNotesPanel } from "./LinkedNotesPanel";
import { type MapFilter, sameFilter } from "./mapFilter";
import { PropertiesPanel } from "./PropertiesPanel";
import { RelationsPanel } from "./RelationsPanel";
import { SimilarNotes } from "./SimilarNotes";
import { TopicPanel } from "./TopicPanel";

const GraphView = lazy(() => import("../../components/GraphView").then((m) => ({ default: m.GraphView })));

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

// What the note's links reach and what they are: the panels sharing one request, and the place
// picked on the map, which narrows the list.
function NoteLinks({ n, wanted }: { n: S["NoteDetail"]; wanted: (target: string) => number | undefined }) {
  const q = useLinkedNotes(n.path);
  const [filter, setFilter] = useState<MapFilter | null>(null);
  return (
    <>
      {q.data?.topic ? (
        <TopicPanel linked={q.data} topic={q.data.topic} filter={filter} onFilter={(f) => setFilter(sameFilter(filter, f) ? null : f)} />
      ) : null}
      <RelationsPanel path={n.path} linked={q.data} />
      {q.data ? (
        <LinkedNotesPanel linked={q.data} unresolved={n.unresolved_targets} wanted={wanted} filter={filter} onClear={() => setFilter(null)} />
      ) : (
        <Panel title="Linked notes"><QueryState query={q}>{() => null}</QueryState></Panel>
      )}
    </>
  );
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
                {n.tags.length ? <span>Tags: {n.tags.join(", ")}</span> : null}
              </p>
              <p className="path">{n.path}</p>
              {n.is_empty ? <p className="notice">This note has no content yet in its kept sections.</p> : null}
            </header>

            <PropertiesPanel n={n} />
            <NoteLinks key={`links|${n.path}`} n={n} wanted={(t) => wantedCount.get(fold(t))} />
            <HierarchyPanel key={n.path} path={n.path} />

            <SimilarNotes path={n.path} />
            <PairDetail />
            <Neighbourhood path={n.path} />
          </>
        )}
      </QueryState>
    </div>
  );
}
