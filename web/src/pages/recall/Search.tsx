import { type ReactNode, useEffect, useState } from "react";
import { useSearchParams } from "react-router";
import { ApiError } from "../../api/client";
import { type SearchMode, useSearch } from "../../api/hooks";
import { NoteLink } from "../../components/NoteLink";
import { ErrorBox } from "../../components/QueryState";
import { searchWords, wordRanges } from "../../names";

const MAX = 300;

function excerpt(text: string): string {
  const flat = text.replace(/\s+/g, " ").trim();
  return flat.length > MAX ? `${flat.slice(0, MAX - 1)}…` : flat;
}

// Wrap the query's words in <mark>, for the Words mode, with or without accents:
// "ca phe" marks "cà phê", as the index matched it.
export function highlight(text: string, query: string): ReactNode {
  const ranges = wordRanges(text, searchWords(query).filter((w) => w.length > 1));
  if (!ranges.length) return text;
  const out: ReactNode[] = [];
  let at = 0;
  ranges.forEach(([s, e], i) => {
    if (s > at) out.push(text.slice(at, s));
    out.push(<mark key={i}>{text.slice(s, e)}</mark>);
    at = e;
  });
  if (at < text.length) out.push(text.slice(at));
  return out;
}

function useSlow(pending: boolean, ms = 1000): boolean {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!pending) {
      setSlow(false);
      return;
    }
    const t = setTimeout(() => setSlow(true), ms);
    return () => clearTimeout(t);
  }, [pending, ms]);
  return slow;
}

export function Search() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const mode: SearchMode = params.get("mode") === "text" ? "text" : "vector";
  const [text, setText] = useState(q);
  useEffect(() => setText(q), [q]);
  const result = useSearch(q, mode);
  const slow = useSlow(result.isFetching && mode === "vector");

  const set = (changes: Record<string, string>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) {
      if (v && !(k === "mode" && v === "vector")) next.set(k, v);
      else next.delete(k);
    }
    setParams(next);
  };

  return (
    <section className="search-page">
      <form
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          set({ q: text.trim() });
        }}
      >
        <label htmlFor="search-q" className="question">What do my notes say about this?</label>
        <div className="search-row">
          <input id="search-q" type="search" value={text} onChange={(e) => setText(e.target.value)} autoFocus placeholder="Ask in Vietnamese or English" />
          <button type="submit">Search</button>
        </div>
        <div className="segmented" role="group" aria-label="Search by">
          <button type="button" aria-pressed={mode === "vector"} onClick={() => set({ mode: "vector" })} title="Nearest chunks by meaning, across languages">
            Meaning
          </button>
          <button type="button" aria-pressed={mode === "text"} onClick={() => set({ mode: "text" })} title="Chunks that contain the words">
            Words
          </button>
        </div>
      </form>

      {!q ? <p className="muted">Search finds the best-matching section of each note.</p> : null}
      {slow ? <p className="muted loading">Loading the embedding model… the first search by meaning takes a few seconds.</p> : null}
      {result.isError ? (
        <ErrorBox error={result.error instanceof ApiError && result.error.status === 503 ? new Error(result.error.message) : result.error} />
      ) : null}
      {result.data ? (
        result.data.length === 0 ? (
          <p className="muted empty">No section matches “{q}”.{mode === "text" ? " Try Meaning, which also finds other wordings." : ""}</p>
        ) : (
          <ol className="hits">
            {result.data.map((h) => (
              <li key={h.uid} className="hit">
                <div className="hit-head">
                  <NoteLink path={h.path} />
                  {h.heading_path ? <span className="muted heading-path">{h.heading_path}</span> : null}
                  <span className="score" title="Similarity score">{h.score.toFixed(3)}</span>
                </div>
                <p className="hit-text">{mode === "text" ? highlight(excerpt(h.text), q) : excerpt(h.text)}</p>
              </li>
            ))}
          </ol>
        )
      ) : null}
    </section>
  );
}
