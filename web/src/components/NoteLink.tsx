import { Link, useLocation } from "react-router";
import { useHealth } from "../api/hooks";
import { noteName, obsidianUrl } from "../names";
import { placeLabel } from "../sections";

export interface FromState {
  from?: { label: string; to: string };
}

// A note's file name, linking to its note page, with its label and an "open in Obsidian" link.
export function NoteLink({ path, label, showLabel = true }: { path: string; label?: string | null; showLabel?: boolean }) {
  const location = useLocation();
  const health = useHealth();
  const here = placeLabel(location.pathname);
  const state: FromState | undefined = here ? { from: { label: here, to: location.pathname + location.search } } : undefined;
  const vault = health.data?.vault_name;
  return (
    <span className="note-link">
      {showLabel && label ? <span className={`label-mark label-${label.toLowerCase()}`} title={label} aria-label={label} /> : null}
      <Link to={`/note?path=${encodeURIComponent(path)}`} state={state} title={path}>
        {noteName(path)}
      </Link>
      {vault ? (
        <a className="obsidian" href={obsidianUrl(vault, path)} title="Open in Obsidian" aria-label={`Open ${noteName(path)} in Obsidian`}>
          <svg viewBox="0 0 12 12" width="11" height="11" aria-hidden="true">
            <path d="M4.5 2.5H2.5v7h7v-2M7 2.5h2.5V5M9.5 2.5 5.5 6.5" fill="none" stroke="currentColor" strokeWidth="1.2" />
          </svg>
        </a>
      ) : null}
    </span>
  );
}
