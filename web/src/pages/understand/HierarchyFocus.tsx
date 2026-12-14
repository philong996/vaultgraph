import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router";
import type { S } from "../../api/client";
import { useHealth, useHierarchyFocus } from "../../api/hooks";
import { HierarchySearch } from "../../components/HierarchySearch";
import type { FromState } from "../../components/NoteLink";
import { QueryState } from "../../components/QueryState";
import { RelationTag } from "../../components/RelationTag";
import { type Down, downLevels, focusUrl, INDEX_PATH, readDown, readUp, type Up } from "../../hierarchy";
import { noteName, obsidianUrl } from "../../names";
import { placeLabel } from "../../sections";
import { Cycles } from "./HierarchyIndex";

const INDENT = 24; // px per level

function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

interface View {
  root: string | null;
  up: Up;
  down: Down;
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
  marker: string;
  className?: string;
  children: React.ReactNode;
  after?: React.ReactNode;
}) {
  return (
    <li className={className ? `outline-row ${className}` : "outline-row"}>
      <span className="outline-level">L{level}</span>
      <div className="outline-note" style={{ marginLeft: level * INDENT }}>
        <span className="outline-marker" aria-hidden="true">
          {marker}
        </span>
        {children}
      </div>
      {after}
    </li>
  );
}

function NoteName({ path, view }: { path: string; view: View }) {
  return <Link to={focusUrl(path, view)}>{noteName(path)}</Link>;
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

function SiblingRows({ siblings, level, view }: { siblings: S["Sibling"][]; level: number; view: View }) {
  return (
    <>
      {siblings.map((s) => (
        <Row key={s.path} level={level} marker="·" className="outline-sibling">
          <NoteName path={s.path} view={view} />
          <RelationTag relation={s.relation} />
        </Row>
      ))}
    </>
  );
}

function AncestorRow({
  a,
  path,
  view,
  open,
  onToggle,
}: {
  a: S["Ancestor"];
  path: S["TreePath"];
  view: View;
  open: boolean;
  onToggle: () => void;
}) {
  return (
    <Row level={a.level} marker="▾" className="outline-ancestor" after={<SiblingsButton siblings={a.siblings} open={open} onToggle={onToggle} />}>
      <NoteName path={a.path} view={view} />
      {a.relation ? <RelationTag relation={a.relation} /> : <span className="outline-meta">root · {plural(path.tree_size, "note")}</span>}
    </Row>
  );
}

// A branch cut at the depth asked for, opened on its own: it fetches the notes below it.
function Branch({ path, level, view }: { path: string; level: number; view: View }) {
  const q = useHierarchyFocus(path, null, downLevels(view.down));
  if (!q.data) return null;
  return <BelowRows nodes={q.data.below} base={level} view={view} />;
}

function BelowRow({ b, base, view }: { b: S["Below"]; base: number; view: View }) {
  const [open, setOpen] = useState(false);
  const level = base + b.level;
  const marker = b.children.length || open ? "▾" : b.truncated ? "▸" : "•";
  return (
    <>
      <Row level={level} marker={marker}>
        <NoteName path={b.path} view={view} />
        <RelationTag relation={b.relation} />
        {b.truncated && !open ? (
          <button type="button" className="siblings-button" aria-expanded={false} onClick={() => setOpen(true)}>
            ▸ {b.size} below, beyond depth {view.down}
          </button>
        ) : null}
      </Row>
      {b.children.length ? <BelowRows nodes={b.children} base={base} view={view} /> : null}
      {open ? <Branch path={b.path} level={level} view={view} /> : null}
    </>
  );
}

function BelowRows({ nodes, base, view }: { nodes: S["Below"][]; base: number; view: View }) {
  return (
    <>
      {nodes.map((b) => (
        <BelowRow key={b.path} b={b} base={base} view={view} />
      ))}
    </>
  );
}

function Outline({ f, path, view }: { f: S["HierarchyFocus"]; path: S["TreePath"]; view: View }) {
  const ancestors = view.up === "1" ? path.ancestors.slice(-1) : path.ancestors;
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
  const opened = [
    { level: path.level, siblings: path.siblings },
    ...[...ancestors].reverse().map((a) => ({ level: a.level, siblings: a.siblings })),
  ].filter((x) => open.has(x.level) && x.siblings.length);
  return (
    <section className="outline-panel" aria-label="Tree around this note">
      <div className="outline-head">
        <span className="outline-level">Level</span>
        <span>
          {ancestors.length ? "Ancestors (muted) · " : ""}this note · {view.down === "all" ? "every level below" : `${plural(Number(view.down), "level")} below`}
        </span>
      </div>
      <ul className="outline">
        {ancestors.map((a) => (
          <AncestorRow key={a.path} a={a} path={path} view={view} open={open.has(a.level)} onToggle={() => toggle(a.level)} />
        ))}
        <Row
          level={path.level}
          marker="▾"
          className="outline-focus"
          after={<SiblingsButton siblings={path.siblings} open={open.has(path.level)} onToggle={() => toggle(path.level)} />}
        >
          <strong aria-current="page">{noteName(f.path)}</strong>
          {path.note_relation ? <RelationTag relation={path.note_relation} /> : null}
          <span className="outline-grow" />
          <span className="outline-meta">{plural(f.size, "note")} below</span>
        </Row>
        <BelowRows nodes={f.below} base={path.level} view={view} />
        {opened.map((x) => (
          <SiblingRows key={x.level} siblings={x.siblings} level={x.level} view={view} />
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
function TreeCards({ f, index, onPick }: { f: S["HierarchyFocus"]; index: number; onPick: (i: number) => void }) {
  const roots = new Set(f.paths.map((p) => p.root)).size;
  const many = f.paths.length > 1;
  return (
    <div className="side-fact">
      <span className="side-label" id="tree-cards-label">
        {roots > 1 ? `In ${plural(roots, "tree")}` : "Tree"}
        {f.paths.length > roots ? ` · ${f.paths.length} paths` : ""}
      </span>
      <ul className="tree-cards" aria-labelledby="tree-cards-label">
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

function SidePanel({
  f,
  path,
  index,
  onPick,
  view,
}: {
  f: S["HierarchyFocus"];
  path: S["TreePath"];
  index: number;
  onPick: (i: number) => void;
  view: View;
}) {
  const parent = path.ancestors[path.ancestors.length - 1];
  const counts = Object.entries(f.relations_below);
  return (
    <aside className="focus-side" aria-label="About this note">
      <TreeCards f={f} index={index} onPick={onPick} />
      <div className="side-fact side-split">
        <span className="side-label">Parent in this tree</span>
        {parent ? (
          <span>
            <NoteName path={parent.path} view={view} /> · {path.note_relation ? <RelationTag relation={path.note_relation} /> : null}
          </span>
        ) : (
          <span className="muted">None: this is the root</span>
        )}
      </div>
      <div className="side-fact side-split">
        <span className="side-label">Relation types below this note</span>
        {counts.length ? (
          <span className="rel-list">
            {counts.map(([r, n]) => (
              <span key={r}>
                <RelationTag relation={r} /> {n}
              </span>
            ))}
          </span>
        ) : (
          <span className="muted">No notes below</span>
        )}
      </div>
    </aside>
  );
}

function Segmented<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: T[];
  value: T;
  onChange: (v: T) => void;
}) {
  return (
    <div className="focus-control" role="group" aria-label={label === "Up" ? "Ancestors" : "Depth below"}>
      <span>{label}</span>
      <div className="segmented">
        {options.map((o) => (
          <button key={o} type="button" aria-pressed={o === value} onClick={() => onChange(o)}>
            {o === "all" ? "All" : o}
          </button>
        ))}
      </div>
    </div>
  );
}

function Focused({ f, note, view }: { f: S["HierarchyFocus"]; note: string; view: View }) {
  const navigate = useNavigate();
  const location = useLocation();
  const health = useHealth();
  const [params, setParams] = useSearchParams();
  // The path picked among the tree cards. Paths keep their order whatever `root` is, so the
  // pick survives the refetch that follows the URL's new root.
  const [chosen, setChosen] = useState<number | null>(null);
  const index = chosen ?? f.selected ?? 0;
  const path = f.paths[index] as S["TreePath"] | undefined;
  const vault = health.data?.vault_name;

  const setParam = (key: string, value: string | null) => {
    const next = new URLSearchParams(params);
    if (value === null) next.delete(key);
    else next.set(key, value);
    setParams(next, { replace: true });
  };

  return (
    <>
      <nav className="focus-crumbs" aria-label="Breadcrumb">
        {location.key !== "default" ? (
          <button type="button" className="back-button" aria-label="Back to the previous note" onClick={() => navigate(-1)}>
            ←
          </button>
        ) : null}
        {path?.ancestors.map((a) => (
          <span key={a.path} className="crumb">
            <NoteName path={a.path} view={view} />
            <span aria-hidden="true">›</span>
          </span>
        ))}
        <span className="crumb-here">{noteName(note)}</span>
      </nav>
      <div className="focus-title">
        <h1>
          <Link
            to={`/note?path=${encodeURIComponent(note)}`}
            state={{ from: { label: placeLabel(location.pathname) ?? "Hierarchy", to: location.pathname + location.search } } satisfies FromState}
            title="Open the note page"
          >
            {noteName(note)}
          </Link>
        </h1>
        {path ? (
          <>
            <Segmented<Up> label="Up" options={["1", "all"]} value={view.up} onChange={(v) => setParam("up", v === "all" ? null : v)} />
            <Segmented<Down>
              label="Down"
              options={["1", "2", "all"]}
              value={view.down}
              onChange={(v) => setParam("down", v === "2" ? null : v)}
            />
          </>
        ) : null}
        {vault ? (
          <a className="button-link" href={obsidianUrl(vault, note)}>
            Open in Obsidian
          </a>
        ) : null}
      </div>
      {f.cycles.length ? (
        <div className="status-line warn" role="status" aria-label="Cycles">
          <span className="status-dot" aria-hidden="true" />
          <div>
            <strong>In a cycle</strong> <span className="muted">· these notes have no root above them</span>
            <Cycles cycles={f.cycles} />
          </div>
        </div>
      ) : null}
      {path ? (
        <div className="focus-body">
          <Outline key={index} f={f} path={path} view={view} />
          <SidePanel
            f={f}
            path={path}
            index={index}
            view={view}
            onPick={(i) => {
              setChosen(i);
              setParam("root", f.paths[i].root);
            }}
          />
        </div>
      ) : (
        <div className="panel">
          <p className="panel-pad">
            Not in any hierarchy yet.{" "}
            <Link to={`/note?path=${encodeURIComponent(note)}`}>Open its note page</Link> to see how it relates to other notes.
          </p>
        </div>
      )}
    </>
  );
}

// One note in the trees: its ancestors on the chosen path, its siblings, and the notes below it.
export function HierarchyFocus() {
  const [params] = useSearchParams();
  const note = params.get("note") ?? "";
  const view: View = { root: params.get("root"), up: readUp(params.get("up")), down: readDown(params.get("down")) };
  const q = useHierarchyFocus(note, view.root, downLevels(view.down));
  if (!note) return <Navigate to={INDEX_PATH} replace />;
  return (
    <section className="hierarchy hierarchy-focus">
      <div className="focus-search">
        <HierarchySearch label="Search any note…" large />
      </div>
      <QueryState query={q}>{(f) => <Focused key={note} f={f} note={note} view={view} />}</QueryState>
    </section>
  );
}
