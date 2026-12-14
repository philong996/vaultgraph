import { type ReactNode, useId, useState } from "react";
import { Link } from "react-router";
import type { S } from "../api/client";
import { useHierarchyFocus } from "../api/hooks";
import { noteName } from "../names";
import { RelationTag } from "./RelationTag";

// A note in the trees, drawn as on the Hierarchy focus page and in the note page's Hierarchy
// panel: the outline around the note, the cards of the trees it is in, and its cycles.
// `linkTo` says where a note's name goes: its focus page there, its note page here.

const INDENT = 24; // px per level

export type LinkTo = (path: string) => string;

export function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

// One row of the outline: the level column, then the note indented by its level.
function Row({
  level,
  marker,
  className,
  children,
  after,
}: {
  level: number;
  marker: ReactNode; // a character, or a Toggle for a row whose children can be hidden
  className?: string;
  children: ReactNode;
  after?: ReactNode;
}) {
  return (
    <li className={className ? `outline-row ${className}` : "outline-row"}>
      <span className="outline-level">L{level}</span>
      <div className="outline-note" style={{ marginLeft: level * INDENT }}>
        {typeof marker === "string" ? (
          <span className="outline-marker" aria-hidden="true">
            {marker}
          </span>
        ) : (
          marker
        )}
        {children}
      </div>
      {after}
    </li>
  );
}

// ▾ / ▸ on a row with children: hides or shows the row's whole subtree.
function Toggle({ path, collapsed, onToggle }: { path: string; collapsed: boolean; onToggle: () => void }) {
  return (
    <button
      type="button"
      className="outline-marker outline-toggle"
      aria-expanded={!collapsed}
      aria-label={`${collapsed ? "Expand" : "Collapse"} ${noteName(path)}`}
      onClick={onToggle}
    >
      <svg viewBox="0 0 12 12" width="12" height="12" aria-hidden="true" className={collapsed ? "chevron closed" : "chevron"}>
        <path d="M3 4.5 6 7.5 9 4.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </button>
  );
}

function Name({ path, linkTo }: { path: string; linkTo: LinkTo }) {
  return <Link to={linkTo(path)}>{noteName(path)}</Link>;
}

// "+N siblings ▸" on a row; the siblings themselves show after the row's whole subtree.
function SiblingsButton({ siblings, open, onToggle }: { siblings: S["Sibling"][]; open: boolean; onToggle: () => void }) {
  if (!siblings.length) return null;
  return (
    <button type="button" className="siblings-button" aria-expanded={open} onClick={onToggle}>
      +{plural(siblings.length, "sibling")} {open ? "▾" : "▸"}
    </button>
  );
}

function SiblingRows({ siblings, level, linkTo }: { siblings: S["Sibling"][]; level: number; linkTo: LinkTo }) {
  return (
    <>
      {siblings.map((s) => (
        <Row key={s.path} level={level} marker="·" className="outline-sibling">
          <Name path={s.path} linkTo={linkTo} />
          <RelationTag relation={s.relation} />
        </Row>
      ))}
    </>
  );
}

interface Below {
  down: number | null; // levels below the note; null for every level
  linkTo: LinkTo;
}

// A branch cut at the depth asked for, opened on its own: it fetches the notes below it.
function Branch({ path, level, down, linkTo }: { path: string; level: number } & Below) {
  const q = useHierarchyFocus(path, null, down);
  if (!q.data) return null;
  return <BelowRows nodes={q.data.below} base={level} down={down} linkTo={linkTo} />;
}

function BelowRow({ b, base, down, linkTo }: { b: S["Below"]; base: number } & Below) {
  const [fetched, setFetched] = useState(false); // a cut branch, opened: its notes are fetched
  const [collapsed, setCollapsed] = useState(false);
  const level = base + b.level;
  const shown = b.children.length > 0 || fetched; // it has rows below it on the page
  const marker = shown ? (
    <Toggle path={b.path} collapsed={collapsed} onToggle={() => setCollapsed(!collapsed)} />
  ) : b.truncated ? (
    "▸"
  ) : (
    "•"
  );
  return (
    <>
      <Row level={level} marker={marker}>
        <Name path={b.path} linkTo={linkTo} />
        <RelationTag relation={b.relation} />
        {b.truncated && !fetched ? (
          <button type="button" className="siblings-button" aria-expanded={false} onClick={() => setFetched(true)}>
            ▸ {b.size} below, beyond depth {down ?? "all"}
          </button>
        ) : null}
        {shown && collapsed ? <span className="outline-meta">{b.size} below</span> : null}
      </Row>
      {!collapsed && b.children.length ? <BelowRows nodes={b.children} base={base} down={down} linkTo={linkTo} /> : null}
      {!collapsed && fetched ? <Branch path={b.path} level={level} down={down} linkTo={linkTo} /> : null}
    </>
  );
}

function BelowRows({ nodes, base, down, linkTo }: { nodes: S["Below"][]; base: number } & Below) {
  return (
    <>
      {nodes.map((b) => (
        <BelowRow key={b.path} b={b} base={base} down={down} linkTo={linkTo} />
      ))}
    </>
  );
}

// The outline around the note on one path: `up` ancestors (muted), the note highlighted,
// the notes below it `down` levels deep. With `moreAbove`, ancestors left out above are
// counted in a first row linking there. Key it by the path shown, so opened siblings reset.
export function HierarchyOutline({
  f,
  path,
  up,
  down,
  linkTo,
  moreAbove,
}: {
  f: S["HierarchyFocus"];
  path: S["TreePath"];
  up: number | "all";
  down: number | null;
  linkTo: LinkTo;
  moreAbove?: string;
}) {
  const ancestors = up === "all" ? path.ancestors : path.ancestors.slice(-up);
  const hidden = path.ancestors.length - ancestors.length;
  // The levels whose siblings are open. Every row after a row is in its subtree, so a
  // row's siblings go after the notes below the focused note, the nearest level first.
  const [open, setOpen] = useState<Set<number>>(new Set());
  const toggle = (level: number) =>
    setOpen((prev) => {
      const next = new Set(prev);
      if (next.has(level)) next.delete(level);
      else next.add(level);
      return next;
    });
  const [belowCollapsed, setBelowCollapsed] = useState(false);
  const opened = [
    { level: path.level, siblings: path.siblings },
    ...[...ancestors].reverse().map((a) => ({ level: a.level, siblings: a.siblings })),
  ].filter((x) => open.has(x.level) && x.siblings.length);
  return (
    <section className="outline-panel" aria-label="Tree around this note">
      <div className="outline-head">
        <span className="outline-level">Level</span>
        <span>
          {ancestors.length ? "Ancestors (muted) · " : ""}this note · {down === null ? "every level below" : `${plural(down, "level")} below`}
        </span>
      </div>
      <ul className="outline">
        {moreAbove && hidden > 0 ? (
          <li className="outline-row outline-more">
            <span className="outline-level" />
            <Link to={moreAbove}>{hidden} more above</Link>
          </li>
        ) : null}
        {ancestors.map((a) => (
          <Row
            key={a.path}
            level={a.level}
            marker="▾"
            className="outline-ancestor"
            after={<SiblingsButton siblings={a.siblings} open={open.has(a.level)} onToggle={() => toggle(a.level)} />}
          >
            <Name path={a.path} linkTo={linkTo} />
            {a.relation ? <RelationTag relation={a.relation} /> : <span className="outline-meta">root · {plural(path.tree_size, "note")}</span>}
          </Row>
        ))}
        <Row
          level={path.level}
          marker={
            f.below.length ? (
              <Toggle path={f.path} collapsed={belowCollapsed} onToggle={() => setBelowCollapsed(!belowCollapsed)} />
            ) : (
              "•"
            )
          }
          className="outline-focus"
          after={<SiblingsButton siblings={path.siblings} open={open.has(path.level)} onToggle={() => toggle(path.level)} />}
        >
          <strong aria-current="page">{noteName(f.path)}</strong>
          {path.note_relation ? <RelationTag relation={path.note_relation} /> : null}
          <span className="outline-grow" />
          <span className="outline-meta">{plural(f.size, "note")} below</span>
        </Row>
        {belowCollapsed ? null : <BelowRows nodes={f.below} base={path.level} down={down} linkTo={linkTo} />}
        {opened.map((x) => (
          <SiblingRows key={x.level} siblings={x.siblings} level={x.level} linkTo={linkTo} />
        ))}
      </ul>
    </section>
  );
}

// One tree the note is in: its root, the notes between the root and this note, the
// note's level, and the tree's size.
function TreeCard({ p }: { p: S["TreePath"] }) {
  const between = p.ancestors.slice(1).map((a) => noteName(a.path));
  return (
    <>
      <span className="tree-card-root">{noteName(p.root)}</span>
      {between.length ? <span className="tree-card-path">via {between.join(" › ")}</span> : null}
      <span className="tree-card-meta">
        {p.level === 0 ? "The root" : `Level ${p.level} of ${p.tree_depth}`} · {plural(p.tree_size, "note")}
      </span>
    </>
  );
}

// The trees the note is in, as cards; with more than one, a click shows that tree.
// `row` lays them side by side, wrapping.
export function TreeCards({
  f,
  index,
  onPick,
  row = false,
}: {
  f: S["HierarchyFocus"];
  index: number;
  onPick: (i: number) => void;
  row?: boolean;
}) {
  const labelId = useId();
  const roots = new Set(f.paths.map((p) => p.root)).size;
  const many = f.paths.length > 1;
  return (
    <div className="side-fact">
      <span className="side-label" id={labelId}>
        {roots > 1 ? `In ${plural(roots, "tree")}` : "Tree"}
        {f.paths.length > roots ? ` · ${f.paths.length} paths` : ""}
      </span>
      <ul className={row ? "tree-cards row" : "tree-cards"} aria-labelledby={labelId}>
        {f.paths.map((p, i) => (
          <li key={i}>
            {many ? (
              <button type="button" className="tree-card" aria-pressed={i === index} onClick={() => onPick(i)}>
                <TreeCard p={p} />
              </button>
            ) : (
              <div className="tree-card">
                <TreeCard p={p} />
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

// Each cycle as its notes in a chain, back to the first.
export function Cycles({ cycles, linkTo }: { cycles: string[][]; linkTo: LinkTo }) {
  return (
    <ul className="cycle-list">
      {cycles.map((c) => (
        <li key={c.join("|")} className="inline-list path-chain">
          {[...c, c[0]].map((p, i) => (
            <Link key={`${p}-${i}`} to={linkTo(p)}>
              {noteName(p)}
            </Link>
          ))}
        </li>
      ))}
    </ul>
  );
}

// The warning line for a note in a cycle.
export function CycleLine({ cycles, linkTo }: { cycles: string[][]; linkTo: LinkTo }) {
  if (!cycles.length) return null;
  return (
    <div className="status-line warn" role="status" aria-label="Cycles">
      <span className="status-dot" aria-hidden="true" />
      <div>
        <strong>In a cycle</strong> <span className="muted">· these notes have no root above them</span>
        <Cycles cycles={cycles} linkTo={linkTo} />
      </div>
    </div>
  );
}
