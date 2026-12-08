import { useEffect, useId, useState } from "react";
import { useNavigate } from "react-router";
import { useFindNotes } from "../api/hooks";
import { LabelMark } from "./LabelMark";

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

// The header's "go to note" box: type part of a title, arrow keys to choose, Enter to open.
export function GoToNote() {
  const [text, setText] = useState("");
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState(false);
  const q = useDebounced(text, 200);
  const found = useFindNotes(q);
  const navigate = useNavigate();
  const listId = useId();
  const hits = found.data ?? [];

  const go = (path: string) => {
    setText("");
    setOpen(false);
    navigate(`/note?path=${encodeURIComponent(path)}`);
  };

  return (
    <div className="goto">
      <input
        type="search"
        role="combobox"
        aria-expanded={open && hits.length > 0}
        aria-controls={listId}
        aria-activedescendant={open && hits[active] ? `${listId}-${active}` : undefined}
        aria-label="Go to note"
        placeholder="Go to note"
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setActive(0);
          setOpen(true);
        }}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onFocus={() => setOpen(true)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setActive((a) => Math.min(a + 1, hits.length - 1));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((a) => Math.max(a - 1, 0));
          } else if (e.key === "Enter" && hits[active]) {
            go(hits[active].path);
          } else if (e.key === "Escape") {
            setOpen(false);
          }
        }}
      />
      {open && text.trim() && hits.length > 0 ? (
        <ul className="goto-list" id={listId} role="listbox">
          {hits.map((h, i) => (
            <li
              key={h.path}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? "active" : undefined}
              onMouseDown={(e) => {
                e.preventDefault();
                go(h.path);
              }}
              onMouseEnter={() => setActive(i)}
            >
              {h.label ? <LabelMark label={h.label} hidden /> : <span className="label-mark" aria-hidden="true" />}
              <span className="goto-title">{h.title}</span>
              <span className="goto-folder">{h.label}</span>
            </li>
          ))}
        </ul>
      ) : null}
      {open && q.trim() && found.isSuccess && hits.length === 0 ? (
        <div className="goto-list goto-none">No note title contains “{q}”.</div>
      ) : null}
    </div>
  );
}
