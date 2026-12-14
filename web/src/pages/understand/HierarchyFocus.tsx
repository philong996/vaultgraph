import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router";
import type { S } from "../../api/client";
import { useHealth, useHierarchyFocus } from "../../api/hooks";
import { HierarchySearch } from "../../components/HierarchySearch";
import type { FromState } from "../../components/NoteLink";
import { QueryState } from "../../components/QueryState";
import { CycleLine, HierarchyOutline, type LinkTo, TreeCards } from "../../components/HierarchyOutline";
import { RelationTag } from "../../components/RelationTag";
import { type Down, downLevels, focusUrl, INDEX_PATH, readDown, readUp, type Up } from "../../hierarchy";
import { noteName, obsidianUrl } from "../../names";
import { placeLabel } from "../../sections";

interface View {
  root: string | null;
  up: Up;
  down: Down;
}

function SidePanel({
  f,
  path,
  index,
  onPick,
  linkTo,
}: {
  f: S["HierarchyFocus"];
  path: S["TreePath"];
  index: number;
  onPick: (i: number) => void;
  linkTo: LinkTo;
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
            <Link to={linkTo(parent.path)}>{noteName(parent.path)}</Link> · {path.note_relation ? <RelationTag relation={path.note_relation} /> : null}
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
  const linkTo: LinkTo = (p) => focusUrl(p, view);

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
            <Link to={linkTo(a.path)}>{noteName(a.path)}</Link>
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
      <CycleLine cycles={f.cycles} linkTo={linkTo} />
      {path ? (
        <div className="focus-body">
          <HierarchyOutline
            key={index}
            f={f}
            path={path}
            up={view.up === "1" ? 1 : "all"}
            down={downLevels(view.down)}
            linkTo={linkTo}
          />
          <SidePanel
            f={f}
            path={path}
            index={index}
            linkTo={linkTo}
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
