import { useState } from "react";
import type { S } from "../api/client";
import { useFindNotes } from "../api/hooks";
import { LabelMark } from "./LabelMark";
import { useDebounced, useListbox } from "./useListbox";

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
  const q = useDebounced(text, 200);
  const found = useFindNotes(q);
  const hits = found.data ?? [];
  const list = useListbox(hits, (note) => {
    setText("");
    list.setOpen(false);
    onPick(note);
  });

  return (
    <div className={["goto", align === "left" ? "goto-left" : "", className ?? ""].filter(Boolean).join(" ")}>
      <input
        type="search"
        {...list.inputProps}
        aria-label={label}
        placeholder={label}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          list.reset();
        }}
      />
      {list.open && text.trim() && hits.length > 0 ? (
        <ul className="goto-list" id={list.listId} role="listbox">
          {hits.map((h, i) => (
            <li key={h.path} {...list.optionProps(i)}>
              {h.label ? <LabelMark label={h.label} hidden /> : <span className="label-mark" aria-hidden="true" />}
              <span className="goto-title">{h.title}</span>
              <span className="goto-folder">{h.label}</span>
            </li>
          ))}
        </ul>
      ) : null}
      {list.open && q.trim() && found.isSuccess && hits.length === 0 ? (
        <div className="goto-list goto-none">No note title contains “{q}”.</div>
      ) : null}
    </div>
  );
}
