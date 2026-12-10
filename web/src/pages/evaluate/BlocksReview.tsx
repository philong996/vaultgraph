import { useCallback, useState } from "react";
import { useSearchParams } from "react-router";
import type { S } from "../../api/client";
import { useNoteBlocks } from "../../api/hooks";
import { Dialog } from "../../components/Dialog";
import { Markdown } from "../../components/Markdown";
import { NoIndexOr } from "../../components/NoIndex";
import { NoteLink } from "../../components/NoteLink";
import { noteName } from "../../names";

type Block = S["Block"];
type State = Block["state"];

// The note under review and the state shown live in the URL (?review=…&state=…), so a reload
// or a link (the note page has one) reopens the window and Back closes it.
const REVIEW = "review";
const STATE = "state";
const STATES: State[] = ["linked", "short", "similar", "new"];
const STATE_LABEL: Record<State, string> = { linked: "Linked", short: "Short", similar: "Similar", new: "New" };
const STATE_HINT: Record<State, string> = {
  linked: "The block links one of these notes",
  short: "Too few words to match",
  similar: "Not linked, but a note is close",
  new: "Nothing close: a candidate for a new note",
};

export function reviewUrl(path: string): string {
  return `/evaluate/reading-gap?${REVIEW}=${encodeURIComponent(path)}`;
}

export function useReviewParam() {
  const [params, setParams] = useSearchParams();
  const set = useCallback(
    (changes: Record<string, string | null>, replace = false) =>
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          for (const [k, v] of Object.entries(changes)) {
            if (v) next.set(k, v);
            else next.delete(k);
          }
          return next;
        },
        { replace },
      ),
    [setParams],
  );
  return {
    path: params.get(REVIEW) ?? "",
    state: params.get(STATE) as State | null,
    open: (path: string) => set({ [REVIEW]: path, [STATE]: null }),
    close: useCallback(() => set({ [REVIEW]: null, [STATE]: null }), [set]),
    show: (state: State | null) => set({ [STATE]: state }, true),
  };
}

// The Blocks cell of a Reading gap row: opens the note's blocks.
export function ReviewButton({ row }: { row: S["ReadingGapRow"] }) {
  const { open } = useReviewParam();
  if (!row.blocks) return <span className="muted">–</span>;
  return (
    <button type="button" className="link-button" onClick={() => open(row.path)} aria-label={`Review the ${row.blocks} blocks of ${noteName(row.path)}`}>
      {row.blocks}
    </button>
  );
}

// The heading a block sits under, without its top-level section ("Content > Practice" -> "Practice").
function subheading(path: string): string {
  return path.split(" > ").slice(1).join(" › ");
}

function groups(blocks: Block[]): { heading: string; blocks: Block[] }[] {
  const out: { heading: string; blocks: Block[] }[] = [];
  for (const b of blocks) {
    const heading = subheading(b.heading_path);
    if (out.length && out[out.length - 1].heading === heading) out[out.length - 1].blocks.push(b);
    else out.push({ heading, blocks: [b] });
  }
  return out;
}

// One note close to a block: a link and a score; the passage behind the score only when asked for.
function Match({ m }: { m: S["BlockMatch"] }) {
  const [open, setOpen] = useState(false);
  return (
    <li>
      <span className="review-match">
        <NoteLink path={m.path} label={m.label} />
        <span className="muted num small">{m.score !== null ? m.score.toFixed(3) : "–"}</span>
        {m.linked ? <span className="muted small">linked</span> : null}
        {m.empty ? <span className="muted small">empty</span> : null}
        {m.excerpt ? (
          <button
            type="button"
            className="link-button small"
            aria-expanded={open}
            aria-label={`${open ? "Hide" : "Show"} the passage of ${noteName(m.path)}`}
            onClick={() => setOpen(!open)}
          >
            {open ? "Hide" : "Passage"}
          </button>
        ) : null}
      </span>
      {open ? (
        <span className="block-excerpt muted small">
          {m.heading ? <span className="block-excerpt-heading">{m.heading}: </span> : null}
          {m.excerpt}
        </span>
      ) : null}
    </li>
  );
}

// One block: its text, rendered as Markdown, on the left; its state and the notes that hold it on the right.
function BlockRow({ b }: { b: Block }) {
  const [all, setAll] = useState(false);
  const long = b.text.split("\n").length > 4 || b.text.length > 400;
  return (
    <li className={`review-block block-${b.state}`}>
      <div className="review-text">
        <Markdown source={b.text} className={long && !all ? "block-text clamped" : "block-text"} />
        {long ? (
          <button type="button" className="link-button small" onClick={() => setAll(!all)}>
            {all ? "Show less" : "Show all"}
          </button>
        ) : null}
      </div>
      <div className="review-side">
        <span className={`badge state state-${b.state}`} title={STATE_HINT[b.state]}>
          {STATE_LABEL[b.state]}
        </span>
        {b.state === "short" ? <p className="muted small">Too short to match ({b.tokens} tokens).</p> : null}
        {b.state === "new" && !b.matches.length ? <p className="muted small">No note close enough to list.</p> : null}
        {b.matches.length ? (
          <ul className="review-matches">
            {b.matches.map((m) => (
              <Match key={m.path} m={m} />
            ))}
          </ul>
        ) : null}
        {b.unresolved.length ? (
          <p className="small">
            Not written yet:{" "}
            {b.unresolved.map((k) => (
              <span key={k} className="wanted">{k} </span>
            ))}
          </p>
        ) : null}
      </div>
    </li>
  );
}

function Body({ path }: { path: string }) {
  const q = useNoteBlocks(path);
  const { state, show } = useReviewParam();
  if (q.isPending) return <p className="muted loading">Loading…</p>;
  if (q.isError) return <NoIndexOr error={q.error} />;
  const data = q.data;
  if (!data.blocks.length) {
    return <p className="muted">No blocks: this note has no Content section, or hasn't been embedded yet.</p>;
  }
  const blocks = data.blocks.filter((b) => !state || b.state === state);
  return (
    <div className="review">
      <div className="review-bar">
        <div className="segmented" role="group" aria-label="Show blocks">
          <button type="button" aria-pressed={!state} onClick={() => show(null)}>
            All {data.blocks.length}
          </button>
          {STATES.map((s) => (
            <button key={s} type="button" aria-pressed={state === s} onClick={() => show(s)} title={STATE_HINT[s]}>
              {data.counts[s] ?? 0} {s}
            </button>
          ))}
        </div>
        <span className="muted small">
          Notes listed: linked, or scoring {data.min_match_score.toFixed(2)} or more. Similar: a note scores{" "}
          {data.min_score.toFixed(2)} or more. Short: under {data.min_tokens} tokens.
        </span>
      </div>
      {blocks.length === 0 ? <p className="muted">No {state} blocks.</p> : null}
      {groups(blocks).map((g, i) => (
        <section key={`${g.heading}-${i}`} className="review-group">
          {g.heading ? <h3 className="block-heading">{g.heading}</h3> : null}
          <ul className="review-list">
            {g.blocks.map((b) => (
              <BlockRow key={b.block} b={b} />
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

// The review window, when the URL names a note.
export function BlocksReview() {
  const { path, close } = useReviewParam();
  if (!path) return null;
  return (
    <Dialog
      wide
      onClose={close}
      title={
        <>
          Blocks of <NoteLink path={path} label="Literature" />
        </>
      }
    >
      <Body path={path} />
    </Dialog>
  );
}
