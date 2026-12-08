import { useCallback } from "react";
import { Link, useSearchParams } from "react-router";
import type { S } from "../../api/client";
import { usePairDetail } from "../../api/hooks";
import { CopyButton } from "../../components/CopyLine";
import { Dialog } from "../../components/Dialog";
import { NoteLink } from "../../components/NoteLink";
import { noteName, relationName } from "../../names";
import { NoIndexOr } from "../../components/NoIndex";
import { relationshipUrl } from "../understand/Relationship";

// The open pair lives in the URL (?detail_a=…&detail_b=…), so a reload or a copied
// link reopens it and Back closes it. Any page that mounts <PairDetail /> can open one.
const A = "detail_a";
const B = "detail_b";

export function usePairParam() {
  const [params, setParams] = useSearchParams();
  const open = useCallback(
    (a: string, b: string) =>
      setParams((prev) => {
        const next = new URLSearchParams(prev);
        next.set(A, a);
        next.set(B, b);
        return next;
      }),
    [setParams],
  );
  const close = useCallback(
    () =>
      setParams((prev) => {
        const next = new URLSearchParams(prev);
        next.delete(A);
        next.delete(B);
        return next;
      }),
    [setParams],
  );
  return { a: params.get(A) ?? "", b: params.get(B) ?? "", open, close };
}

// A button that opens the details of a pair.
export function DetailsButton({ a, b, label = "Details" }: { a: string; b: string; label?: string }) {
  const { open } = usePairParam();
  return (
    <button type="button" className="link-button" onClick={() => open(a, b)} aria-label={`${label}: ${noteName(a)} and ${noteName(b)}`}>
      {label}
    </button>
  );
}

// The details window, when the URL names a pair.
export function PairDetail() {
  const { a, b, close } = usePairParam();
  if (!a || !b) return null;
  return (
    <Dialog
      onClose={close}
      title={
        <>
          {noteName(a)} <span className="muted">↔</span> {noteName(b)}
        </>
      }
    >
      <PairBody a={a} b={b} />
    </Dialog>
  );
}

function PairBody({ a, b }: { a: string; b: string }) {
  const q = usePairDetail(a, b);
  if (q.isPending) return <p className="muted loading">Loading…</p>;
  if (q.isError) return <NoIndexOr error={q.error} />;
  const d = q.data;
  return (
    <div className="pair-detail">
      <div className="pair-notes">
        <div className="pair-note">
          <span className="pair-side">A</span>
          <span>
            <NoteLink path={d.a} label={d.a_label} />
            {d.a_subtype ? <span className="muted"> · {d.a_subtype}</span> : null}
          </span>
          <span className="pair-copy">
            <CopyButton text={d.paste_into_b} label="Copy link" title={`Copy ${d.paste_into_b}, to paste into ${noteName(d.b)}`} />
          </span>
        </div>
        <div className="pair-note">
          <span className="pair-side">B</span>
          <span>
            <NoteLink path={d.b} label={d.b_label} />
            {d.b_subtype ? <span className="muted"> · {d.b_subtype}</span> : null}
          </span>
          <span className="pair-copy">
            <CopyButton text={d.paste_into_a} label="Copy link" title={`Copy ${d.paste_into_a}, to paste into ${noteName(d.a)}`} />
          </span>
        </div>
        <div className="pair-score">
          {d.score != null ? <>Best chunk score <strong>{d.score.toFixed(3)}</strong></> : <span className="muted">One of the notes has no chunks.</span>}
          {d.possible_duplicate ? <span className="badge duplicate">duplicate?</span> : null}
          {d.linked ? <span className="badge">already linked</span> : null}
          <Link className="pair-path" to={relationshipUrl(d.a, d.b)}>How are they connected?</Link>
        </div>
      </div>

      <section aria-labelledby="pair-chunks">
        <h3 id="pair-chunks">
          Matching chunks <span className="count">{d.chunk_pairs.length}</span>
        </h3>
        <p className="muted small">Every chunk of A against every chunk of B, best first; open one to read both. The best pair is the score above.</p>
        {d.chunk_pairs.map((p) => (
          <details key={`${p.a.uid}|${p.b.uid}`} className="chunk-pair">
            <summary>
              <span className="num">{p.score.toFixed(3)}</span> {p.a.heading || "top of note"} <span className="muted">↔</span>{" "}
              {p.b.heading || "top of note"}
            </summary>
            <div className="chunk-columns">
              <Chunk side="A" chunk={p.a} />
              <Chunk side="B" chunk={p.b} />
            </div>
          </details>
        ))}
      </section>

      <section aria-labelledby="pair-both">
        <h3 id="pair-both">
          Linked to both <span className="count">{d.linked_to_both.length}</span>
        </h3>
        {d.linked_to_both.length ? (
          <>
            <p className="muted small">Open one to see each link, the way it is written: the note it is in, then the note it points to.</p>
            {d.linked_to_both.map((n) => (
              <details key={n.path} className="chunk-pair linked-both">
                <summary>
                  <NoteLink path={n.path} label={n.label} />{" "}
                  <span className="muted small">
                    {n.edges.length} {n.edges.length === 1 ? "link" : "links"}
                  </span>
                </summary>
                <ul className="link-edges">
                  {n.edges.map((e) => (
                    <li key={`${e.source}|${e.type}|${e.target}`}>
                      <NoteLink path={e.source} label={e.source_label} />
                      <span className="link-edge-type">
                        <span className="muted">—</span> {relationName(e.type)} <span className="muted">→</span>
                      </span>
                      <NoteLink path={e.target} label={e.target_label} />
                    </li>
                  ))}
                </ul>
              </details>
            ))}
          </>
        ) : (
          <p className="muted small">No note is linked to both yet.</p>
        )}
      </section>
    </div>
  );
}

function Chunk({ side, chunk }: { side: string; chunk: S["ChunkText"] }) {
  return (
    <div className="chunk">
      <div className="chunk-head">
        <span className="pair-side">{side}</span> {chunk.heading || "top of note"}
      </div>
      <div className="chunk-text">{chunk.text}</div>
    </div>
  );
}
