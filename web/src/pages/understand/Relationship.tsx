import { Link, useSearchParams } from "react-router";
import { Count, Num } from "../../components/Count";
import type { S } from "../../api/client";
import { usePath } from "../../api/hooks";
import { NoteLink } from "../../components/NoteLink";
import { NoteSearchBox } from "../../components/NoteSearchBox";
import { QueryState } from "../../components/QueryState";
import { noteName } from "../../names";

type Path = S["NotePath"];
type Step = S["PathStep"];
type Edge = S["StepEdge"];

const LENGTHS = [2, 4, 6, 8, 10, 12];

// The link to this tab for a pair, from the note page and the Suggested links window.
export function relationshipUrl(a: string, b: string): string {
  return `/understand/relationship?${new URLSearchParams({ a, b })}`;
}

// How an edge reads on a step: "links to", the relation as written, or the frontmatter field.
function edgeLabel(e: Edge): string {
  if (e.type === "LINKS_TO") return "links to";
  return e.field ?? e.relation;
}

function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

// One step between two notes: the edges written each way, with an arrow for the direction.
function StepMark({ step }: { step: Step }) {
  const marks = [
    { forward: false, edges: step.edges.filter((e) => !e.forward) },
    { forward: true, edges: step.edges.filter((e) => e.forward) },
  ].filter((m) => m.edges.length);
  return (
    <span className="path-step">
      {marks.map((m) => {
        const typed = m.edges.some((e) => e.type !== "LINKS_TO");
        const label = m.edges.map(edgeLabel).join(", ");
        return (
          <span key={String(m.forward)} className={typed ? "step-mark typed" : "step-mark"} title={m.forward ? `${noteName(step.source.path)} ${label} ${noteName(step.target.path)}` : `${noteName(step.target.path)} ${label} ${noteName(step.source.path)}`}>
            {m.forward ? `—${label}→` : `←${label}—`}
          </span>
        );
      })}
    </span>
  );
}

// Where an edge is written: the relation's line, the link's sections, or the frontmatter field.
function evidence(e: Edge): string {
  if (e.evidence) return e.evidence;
  if (e.field) return `frontmatter: ${e.field}`;
  return e.sections.map((s) => s || "top of note").join(" · ");
}

// One path: the notes read left to right, opening to the evidence of each step.
function PathRow({ path }: { path: Path }) {
  return (
    <details className="path-row">
      <summary>
        {path.steps.map((s, i) => (
          <span key={i} className="path-pair">
            <NoteLink path={s.source.path} label={s.source.label} />
            <StepMark step={s} />
          </span>
        ))}
        <NoteLink path={path.notes[path.notes.length - 1].path} label={path.notes[path.notes.length - 1].label} />
      </summary>
      <ol className="path-evidence">
        {path.steps.map((s, i) =>
          s.edges.map((e) => {
            const [from, to] = e.forward ? [s.source.path, s.target.path] : [s.target.path, s.source.path];
            return (
              <li key={`${i}|${e.type}|${e.forward}`}>
                <span className="muted">
                  {noteName(from)} <span className={e.type === "LINKS_TO" ? "evidence-relation" : "evidence-relation typed"}>{edgeLabel(e)}</span> {noteName(to)}:
                </span>{" "}
                {evidence(e)}
              </li>
            );
          }),
        )}
      </ol>
    </details>
  );
}

function Result({ d, showHops }: { d: S["PathExplanation"]; showHops: (hops: number) => void }) {
  const compare = (
    <Link to={`/connect/missing-links?${new URLSearchParams({ detail_a: d.a.path, detail_b: d.b.path })}`}>Compare their text</Link>
  );
  if (!d.paths.length) {
    if (d.distance != null) {
      return (
        <p className="path-message">
          They are {plural(d.distance, "step")} apart.{" "}
          <button type="button" onClick={() => showHops(d.distance!)}>
            Show the {d.distance}-step paths
          </button>
        </p>
      );
    }
    const unlinked = [d.a_linked ? null : d.a, d.b_linked ? null : d.b].filter((n) => n !== null);
    return (
      <div className="path-message">
        <p>No chain of links joins them within {d.search_hops} steps.</p>
        {unlinked.map((n) => (
          <p key={n.path}>{noteName(n.path)} has no links.</p>
        ))}
        <p>{compare}</p>
      </div>
    );
  }
  return (
    <>
      <p className="path-summary">
        <Count n={d.distance!} one="step" /> apart · <Count n={d.paths.length} one="path" />
        {d.more_paths ? <span className="muted"> and <Num>{d.more_paths}</Num> more of the same length</span> : null}
      </p>
      <div className="path-list">
        {d.paths.map((p) => (
          <PathRow key={p.notes.map((n) => n.path).join("|")} path={p} />
        ))}
      </div>
      {d.typed_path ? (
        <section aria-labelledby="typed-path">
          <h3 id="typed-path">Through typed relations only</h3>
          <div className="path-list">
            <PathRow path={d.typed_path} />
          </div>
        </section>
      ) : null}
    </>
  );
}

// A chosen end: the note as a chip with ✕, or the box to find one.
function End({ label, path, onPick, onClear }: { label: string; path: string; onPick: (path: string) => void; onClear: () => void }) {
  return (
    <div className="path-end">
      <span className="path-end-label">{label}</span>
      {path ? (
        <span className="filter-chip">
          {noteName(path)}
          <button type="button" aria-label={`Clear ${label}`} onClick={onClear}>
            ✕
          </button>
        </span>
      ) : (
        <NoteSearchBox label={`${label} note`} align="left" onPick={(n) => onPick(n.path)} />
      )}
    </div>
  );
}

// Understand › Relationship explanation: the shortest paths between two notes, from the graph alone.
export function Relationship() {
  const [params, setParams] = useSearchParams();
  const a = params.get("a") ?? "";
  const b = params.get("b") ?? "";
  const hopsParam = Number(params.get("hops")) || undefined;
  const q = usePath(a, b, hopsParam);
  const hops = hopsParam ?? q.data?.hops ?? 6;

  const set = (changes: Record<string, string | undefined>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) {
      if (v) next.set(k, v);
      else next.delete(k);
    }
    setParams(next);
  };

  return (
    <section className="relationship-page">
      <p className="lede">The shortest chains of links and relations between two notes, as you wrote them. Paths with more typed relations come first.</p>
      <div className="path-ends">
        <End label="From" path={a} onPick={(p) => set({ a: p })} onClear={() => set({ a: undefined })} />
        <button type="button" className="swap" aria-label="Swap the notes" title="Swap the notes" disabled={!a && !b} onClick={() => set({ a: b, b: a })}>
          ⇄
        </button>
        <End label="To" path={b} onPick={(p) => set({ b: p })} onClear={() => set({ b: undefined })} />
        <label className="path-hops">
          within{" "}
          <select value={hops} onChange={(e) => set({ hops: e.target.value })}>
            {[...new Set([...LENGTHS, hops])].sort((x, y) => x - y).map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>{" "}
          steps
        </label>
      </div>
      {!a || !b ? (
        <p className="muted">Pick two notes to see how they are connected.</p>
      ) : a === b ? (
        <p className="muted">Pick two different notes.</p>
      ) : (
        <QueryState query={q}>{(d) => <Result d={d} showHops={(n) => set({ hops: String(n) })} />}</QueryState>
      )}
    </section>
  );
}
