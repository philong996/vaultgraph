import { useEffect, useId, useState } from "react";
import type { S } from "../api/client";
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

// A box to find a note by part of its title, with or without accents (/api/notes):
// arrow keys to choose, Enter or a click to pick. The header's "go to note" box opens the
// picked note; other pages use the note it picks.
export function NoteSearchBox({
  label,
  onPick,
  align = "right",
  className,
}: {
  label: string;
  onPick: (note: S["NoteRef"]) => void;
  align?: "left" | "right";
  className?: string;
}) {
  const [text, setText] = useState("");
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState(false);
  const q = useDebounced(text, 200);
  const found = useFindNotes(q);
  const listId = useId();
  const hits = found.data ?? [];

  const pick = (note: S["NoteRef"]) => {
    setText("");
    setOpen(false);
    onPick(note);
  };

  return (
    <div className={["goto", align === "left" ? "goto-left" : "", className ?? ""].filter(Boolean).join(" ")}>
      <input
        type="search"
        role="combobox"
        aria-expanded={open && hits.length > 0}
        aria-controls={listId}
        aria-activedescendant={open && hits[active] ? `${listId}-${active}` : undefined}
        aria-label={label}
        placeholder={label}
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
            pick(hits[active]);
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
                pick(h);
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
