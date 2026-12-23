import { type ReactNode, useId, useState } from "react";
import { Link, useLocation } from "react-router";
import type { S } from "../api/client";
import { placeLabel } from "../sections";
import { LABELS } from "./LabelMark";
import type { FromState } from "./NoteLink";

type Side = S["CompassSide"];
type Row = S["CompassRow"];
type EdgeNote = S["EdgeNote"];

const ARROW: Record<Side["side"], string> = { north: "↑", south: "↓", west: "←", east: "→" };
const KEY: Record<Side["side"], string> = { north: "N", south: "S", west: "W", east: "E" };

// The relation's label as it reads from this note. Where position doesn't say which note
// wrote it (west, east, the links under the compass): "Supports →" when this note did,
// "← Supported by" when the other did.
function relationLabel(r: Row, arrows: boolean): string {
  if (!arrows || r.direction === "both") return r.label;
  return r.direction === "out" ? `${r.label} →` : `← ${r.label}`;
}

// A related note as a chip: its title and subtype; a click opens its note page, and so its compass.
function Chip({ n }: { n: EdgeNote }) {
  const location = useLocation();
  const here = placeLabel(location.pathname);
  const state: FromState | undefined = here ? { from: { label: here, to: location.pathname + location.search } } : undefined;
  return (
    <Link className="compass-chip" to={`/note?path=${encodeURIComponent(n.path)}`} state={state} title={n.path}>
      <span>{n.title}</span>
      {n.subtype ? <span className="compass-chip-subtype">{n.subtype}</span> : null}
      {n.count && n.count > 1 ? <span className="compass-chip-subtype">×{n.count}</span> : null}
    </Link>
  );
}

function Chips({ notes }: { notes: EdgeNote[] }) {
  return (
    <div className="compass-chips">
      {notes.map((n) => <Chip key={n.path} n={n} />)}
    </div>
  );
}

function Rows({ rows, arrows }: { rows: Row[]; arrows: boolean }) {
  return (
    <>
      {rows.map((r) => (
        <div key={`${r.relation}-${r.direction}`} className="compass-rel">
          <h4 className="compass-relation">{relationLabel(r, arrows)}</h4>
          <Chips notes={r.notes} />
        </div>
      ))}
    </>
  );
}

function Zone({ side }: { side: Side }) {
  const count = new Set(side.rows.flatMap((r) => r.notes.map((n) => n.path))).size;
  const empty = side.rows.length === 0;
  return (
    <section className={`compass-zone compass-${side.side}${empty ? " is-empty" : ""}`} aria-label={side.name}>
      <header className="compass-zone-header">
        <span aria-hidden="true">{ARROW[side.side]}</span>
        <h3>{side.name}</h3>
        <span className="compass-count" title={`${count} notes`}>{count}</span>
        <kbd className="compass-key" aria-hidden="true">{KEY[side.side]}</kbd>
      </header>
      {empty ? null : (
        <div className="compass-zone-body">
          <Rows rows={side.rows} arrows={side.side === "west" || side.side === "east"} />
        </div>
      )}
    </section>
  );
}

function Line({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="compass-line" aria-label={title}>
      <h3>{title}</h3>
      <div className="compass-line-body">{children}</div>
    </section>
  );
}

// Plain links in one direction, as the note types and their counts; a click on a type shows
// its notes, one type at a time, in a box that scrolls when there are many.
function LinkGroups({ title, notes }: { title: string; notes: EdgeNote[] }) {
  const [open, setOpen] = useState<string | null>(null);
  const id = useId();
  if (!notes.length) return null;
  const typeOf = (n: EdgeNote) => (n.label && LABELS.includes(n.label) ? n.label : "Other");
  const groups = [...LABELS, "Other"]
    .map((type) => ({ type, notes: notes.filter((n) => typeOf(n) === type) }))
    .filter((g) => g.notes.length);
  const shown = groups.find((g) => g.type === open);
  return (
    <div className="link-groups">
      <div className="link-groups-row">
        <h4 className="compass-relation">{title}</h4>
        {groups.map((g) => (
          <button
            key={g.type}
            type="button"
            className="link-group-button"
            aria-expanded={g.type === open}
            aria-controls={g.type === open ? id : undefined}
            onClick={() => setOpen(g.type === open ? null : g.type)}
          >
            <span aria-hidden="true">{g.type === open ? "▾" : "▸"}</span> {g.type} <span className="compass-count">{g.notes.length}</span>
          </button>
        ))}
      </div>
      {shown ? (
        <div id={id} key={shown.type} className="link-group-notes">
          <Chips notes={shown.notes} />
        </div>
      ) : null}
    </div>
  );
}

// A note's relations placed around it: broader ideas above, narrower ones and what follows
// below, related ideas to the left, contrasts to the right. Under it, the links on no side.
// `wanted(target)`: how many notes link to a note that doesn't exist.
export function Compass({ c, wanted }: { c: S["Compass"]; wanted: (target: string) => number | undefined }) {
  return (
    <div className="compass-wrap">
      <div className="compass">
        <Zone side={c.north} />
        <Zone side={c.west} />
        <div className="compass-center" aria-label="This note">
          <strong className="compass-center-title">{c.title}</strong>
          <span className="compass-badges">
            {c.label ? <span className={`badge label-${c.label.toLowerCase()}`}>{c.label}</span> : null}
            {c.subtype ? <span className="badge">{c.subtype}</span> : null}
          </span>
        </div>
        <Zone side={c.east} />
        <Zone side={c.south} />
      </div>

      {c.links_out.length || c.links_in.length ? (
        <section key={c.path} className="compass-plain" aria-label="Plain links">
          <LinkGroups title="Plain links to →" notes={c.links_out} />
          <LinkGroups title="← Plain links from" notes={c.links_in} />
        </section>
      ) : null}

      {c.other.length ? (
        <Line title="Other links">
          <Rows rows={c.other} arrows />
        </Line>
      ) : null}

      {c.unresolved.length ? (
        <Line title="Not written yet">
          <div className="compass-chips">
            {c.unresolved.map((t) => {
              const n = wanted(t);
              return (
                <span key={t} className="compass-chip is-missing">
                  <span>{t}</span>
                  {n && n > 1 ? <span className="compass-chip-subtype">wanted by {n} notes</span> : null}
                </span>
              );
            })}
          </div>
        </Line>
      ) : null}
    </div>
  );
}
