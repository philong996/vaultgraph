import { useId, useMemo, useState } from "react";
import { matchesWords, noteName, searchWords } from "../names";

const SHOWN = 12;

// A note filter you can type into: the notes present in the list (with how many rows
// each has), matched by every word of the query, with or without accents.
export function NotePicker({ label, notes, onPick }: { label: string; notes: [string, number][]; onPick: (path: string) => void }) {
  const [text, setText] = useState("");
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState(false);
  const listId = useId();
  const hits = useMemo(() => {
    const words = searchWords(text);
    if (!words.length) return [];
    return notes.filter(([p]) => matchesWords(noteName(p), words)).slice(0, SHOWN);
  }, [notes, text]);

  const pick = (path: string) => {
    setText("");
    setOpen(false);
    onPick(path);
  };

  return (
    <label className="filter-field note-picker">
      <span>{label}</span>
      <span className="goto">
        <input
          type="search"
          role="combobox"
          aria-expanded={open && hits.length > 0}
          aria-controls={listId}
          aria-activedescendant={open && hits[active] ? `${listId}-${active}` : undefined}
          aria-label={label}
          placeholder="Any"
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setActive(0);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => setTimeout(() => setOpen(false), 150)}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") {
              e.preventDefault();
              setActive((a) => Math.min(a + 1, hits.length - 1));
            } else if (e.key === "ArrowUp") {
              e.preventDefault();
              setActive((a) => Math.max(a - 1, 0));
            } else if (e.key === "Enter") {
              e.preventDefault();
              if (hits[active]) pick(hits[active][0]);
            } else if (e.key === "Escape") {
              setOpen(false);
            }
          }}
        />
        {open && hits.length > 0 ? (
          <ul className="goto-list" id={listId} role="listbox">
            {hits.map(([path, n], i) => (
              <li
                key={path}
                id={`${listId}-${i}`}
                role="option"
                aria-selected={i === active}
                className={i === active ? "active" : undefined}
                onMouseDown={(e) => {
                  e.preventDefault();
                  pick(path);
                }}
                onMouseEnter={() => setActive(i)}
              >
                <span className="goto-title">{noteName(path)}</span>
                <span className="goto-folder">{n}</span>
              </li>
            ))}
          </ul>
        ) : null}
        {open && text.trim() && hits.length === 0 ? <span className="goto-list goto-none">No note in the list matches.</span> : null}
      </span>
    </label>
  );
}
