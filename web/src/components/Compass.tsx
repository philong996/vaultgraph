import { Link, useLocation } from "react-router";
import type { S } from "../api/client";
import { placeLabel } from "../sections";
import type { FromState } from "./NoteLink";

type Side = S["CompassSide"];
type Row = S["CompassRow"];
type EdgeNote = S["EdgeNote"];

const ARROW: Record<Side["side"], string> = { north: "↑", south: "↓", west: "←", east: "→" };
const KEY: Record<Side["side"], string> = { north: "N", south: "S", west: "W", east: "E" };

// The relation's label as it reads from this note. Where position doesn't say which note
// wrote it (west, east): "Supports →" when this note did,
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
      {empty ? (
        <p className="compass-questions">{side.questions.join(" ")}</p>
      ) : (
        <div className="compass-zone-body">
          <Rows rows={side.rows} arrows={side.side === "west" || side.side === "east"} />
        </div>
      )}
    </section>
  );
}

// A note's typed relations placed around it: broader ideas above, narrower ones and what
// follows below, related ideas to the left, contrasts to the right.
export function Compass({ c }: { c: S["Compass"] }) {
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
    </div>
  );
}
