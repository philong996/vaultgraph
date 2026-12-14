import { type ReactNode, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import type { S } from "../api/client";
import { useHierarchySearch } from "../api/hooks";
import { focusUrl } from "../hierarchy";
import { noteName, searchWords, wordRanges } from "../names";
import { useDebounced, useListbox } from "./useListbox";

const FEW = 8;
const ALL = 50;

// The title with the query's words in bold, matched with or without accents.
function Highlighted({ text, query }: { text: string; query: string }) {
  const ranges = wordRanges(text, searchWords(query));
  const parts: ReactNode[] = [];
  let at = 0;
  for (const [a, b] of ranges) {
    if (a > at) parts.push(text.slice(at, a));
    parts.push(<strong key={a}>{text.slice(a, b)}</strong>);
    at = b;
  }
  parts.push(text.slice(at));
  return <>{parts}</>;
}

function context(h: S["HierarchyHit"]): string {
  if (h.is_root) return `${h.size} ${h.size === 1 ? "note" : "notes"} below`;
  if (h.root) return `${noteName(h.root)} · L${h.level}`;
  return "";
}

function tag(h: S["HierarchyHit"]): string {
  if (h.is_root) return "root";
  if (h.trees) return `in ${h.trees} ${h.trees === 1 ? "tree" : "trees"}`;
  return "no tree";
}

// The Hierarchy's search box: any note in the vault, the notes in a tree first, each with
// its place. Picking one opens it in focus. "/" anywhere on the page focuses the box.
export function HierarchySearch({ label, large = false }: { label: string; large?: boolean }) {
  const navigate = useNavigate();
  const input = useRef<HTMLInputElement>(null);
  const [text, setText] = useState("");
  const [limit, setLimit] = useState(FEW);
  const q = useDebounced(text, 150);
  const found = useHierarchySearch(q, limit);
  const hits = text.trim() ? (found.data ?? []) : [];
  const list = useListbox(hits, (h) => {
    setText("");
    list.setOpen(false);
    navigate(focusUrl(h.path));
  });

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      const typing = t && (t.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName));
      if (e.key === "/" && !typing && !e.metaKey && !e.ctrlKey && !e.altKey) {
        e.preventDefault();
        input.current?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div className={large ? "hsearch hsearch-large" : "hsearch"}>
      <input
        ref={input}
        type="search"
        {...list.inputProps}
        aria-label={label}
        placeholder={label}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setLimit(FEW);
          list.reset();
        }}
      />
      {list.open && hits.length > 0 ? (
        <div className="hsearch-pop">
          <ul className="hsearch-list" id={list.listId} role="listbox" aria-label="Matching notes">
            {hits.map((h, i) => (
              <li key={h.path} {...list.optionProps(i)}>
                <span className="hsearch-title">
                  <Highlighted text={h.title} query={q} />
                </span>
                <span className="hsearch-context">{context(h)}</span>
                <span className="hsearch-tag">{tag(h)}</span>
              </li>
            ))}
          </ul>
          <div className="hsearch-foot">
            <span>↑↓ to move · Enter to open · Esc to close</span>
            {limit === FEW && hits.length >= FEW ? (
              <button type="button" className="link-button" onMouseDown={(e) => e.preventDefault()} onClick={() => setLimit(ALL)}>
                Show all matches
              </button>
            ) : null}
          </div>
        </div>
      ) : null}
      {list.open && q.trim() && found.isSuccess && hits.length === 0 ? (
        <div className="hsearch-pop hsearch-none">No note title contains “{q}”.</div>
      ) : null}
    </div>
  );
}
