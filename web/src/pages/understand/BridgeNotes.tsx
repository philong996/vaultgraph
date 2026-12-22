import type { ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import type { S } from "../../api/client";
import { useBridgeNotes } from "../../api/hooks";
import { applyFilter, type BridgeNoteRow, bucketOf, FILTERS, KIND_ORDER, type Metric, PATHS, readFilter, SPREAD } from "../../bridgeNoteFilters";
import type { Filter } from "../../listFilters";
import { type Column, DataTable } from "../../components/DataTable";
import { Dialog } from "../../components/Dialog";
import { FilterBar } from "../../components/FilterBar";
import { type Bin, binCounts, Histogram } from "../../components/Histogram";
import { NoteLink } from "../../components/NoteLink";
import { ErrorBox, QueryState } from "../../components/QueryState";
import { noteName } from "../../names";
import { topicUrl } from "../../topics";

const PAGE_SIZE = 50;
const DETAIL = "detail"; // the URL parameter of the open window: a bridge note's path

const percent = (paths: number) => `${(100 * paths).toFixed(1)}%`;
const TopicLink = ({ t }: { t: S["TopicRef"] }) => <Link to={topicUrl(t.key)}>{t.label}</Link>;
const notes = (n: number) => `${n} ${n === 1 ? "note" : "notes"}`;
const inOwnTopic = (r: BridgeNoteRow) => r.linked - r.connects.reduce((sum, c) => sum + c.notes.length, 0);

// A topic, and how many notes the row's note is linked with there.
const TopicCount = ({ t, n }: { t: S["TopicRef"]; n: number }) => (
  <>
    <TopicLink t={t} /> <span className="muted topic-count">{notes(n)}</span>
  </>
);
const edgeUrl = (a: string, b: string) =>
  `/understand/topic-clusters?${new URLSearchParams({ edge_a: a, edge_b: b })}`; // the topic map's panel for the pair

// The open window lives in the URL, so a reload or a copied link reopens it and Back closes it.
function useDetail() {
  const [params, setParams] = useSearchParams();
  const set = (path: string | null) =>
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      if (path) next.set(DETAIL, path);
      else next.delete(DETAIL);
      return next;
    });
  return { path: params.get(DETAIL), open: (path: string) => set(path), close: () => set(null) };
}

// The other bridge notes between two topics, from either side.
const between = (rows: BridgeNoteRow[], a: string, b: string) =>
  rows.filter((r) => (r.topic.key === a && r.connects.some((c) => c.topic.key === b)) || (r.topic.key === b && r.connects.some((c) => c.topic.key === a)));

// One bridge note: for each pair of topics it joins, the notes it is linked with on the other side
// and the other bridge notes between the same two topics.
function BridgeDetail({ row, rows, onOpen, onClose }: { row: BridgeNoteRow; rows: BridgeNoteRow[]; onOpen: (path: string) => void; onClose: () => void }) {
  return (
    <Dialog title={noteName(row.path)} onClose={onClose}>
      <div className="bridge-detail">
        <p>
          <NoteLink path={row.path} label={row.label} /> · {row.kind} · rank {row.rank} · Paths {percent(row.paths)} · Spread {row.spread.toFixed(2)}
        </p>
        {row.connects.map((c) => {
          const others = between(rows, row.topic.key, c.topic.key).filter((r) => r.path !== row.path);
          return (
            <section key={c.topic.key} aria-label={`${row.topic.label} to ${c.topic.label}`}>
              <h3>
                <TopicLink t={row.topic} /> → <TopicLink t={c.topic} />
              </h3>
              <h4>Linked with, in {c.topic.label}</h4>
              <ul>
                {c.notes.map((n) => (
                  <li key={n.path}>
                    <NoteLink path={n.path} label={n.label} />
                  </li>
                ))}
              </ul>
              <h4>Other bridge notes between these topics</h4>
              {others.length ? (
                <ul>
                  {others.map((r) => (
                    <li key={r.path}>
                      <span className="muted">#{r.rank}</span>
                      <button type="button" className="link-button" onClick={() => onOpen(r.path)}>
                        {noteName(r.path)}
                      </button>
                      <span className="muted">
                        in {r.topic.label} · {percent(r.paths)}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted">None: this note is the only one.</p>
              )}
              <p>
                <Link to={edgeUrl(row.topic.key, c.topic.key)}>Every linked pair between these topics, on the topic map</Link>
              </p>
            </section>
          );
        })}
      </div>
    </Dialog>
  );
}

// The buckets of the two values, for the histograms and the shading of the table. Paths is skewed (most notes carry few
// routes), so its bins widen as they go up.

const columns: Column<BridgeNoteRow>[] = [
  { key: "rank", label: "Rank", width: "1%", value: (r) => r.rank, numeric: true },
  { key: "path", label: "Note", width: "28%", truncate: true, value: (r) => noteName(r.path), render: (r) => <NoteLink path={r.path} label={r.label} /> },
  { key: "subtype", label: "Subtype", width: "8%", value: (r) => r.subtype, nowrap: true },
  { key: "from", label: "From", width: "17%", value: (r) => r.topic.label, render: (r) => <TopicCount t={r.topic} n={inOwnTopic(r)} /> },
  {
    key: "to",
    label: "To",
    width: "21%",
    value: (r) => r.connects.map((c) => c.topic.label).join(", "),
    filterText: (r) => r.connects.flatMap((c) => c.notes.map((n) => noteName(n.path))).join(" "),
    render: (r) => (
      <ul className="bridge-to">
        {r.connects.map((c) => (
          <li key={c.topic.key}>
            <TopicCount t={c.topic} n={c.notes.length} />
          </li>
        ))}
      </ul>
    ),
  },
  { key: "kind", label: "Kind", value: (r) => KIND_ORDER.indexOf(r.kind), render: (r) => r.kind, nowrap: true, filterable: false },
  { key: "paths", label: "Paths", value: (r) => r.paths, render: (r) => percent(r.paths), cellStyle: (r) => shade(PATHS, r), numeric: true },
  { key: "spread", label: "Spread", value: (r) => r.spread, render: (r) => r.spread.toFixed(2), cellStyle: (r) => shade(SPREAD, r), numeric: true },
];

const pct = (x: number) => `${+(100 * x).toFixed(1)}%`;

const median = (values: number[]) => {
  const v = [...values].sort((a, b) => a - b);
  const m = Math.floor(v.length / 2);
  return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2;
};

// How a value is spread over the notes the other filters keep: its own filter is shown as the
// chosen bar, so the rest stay in view. A click on a bar sets the filter, again clears it.
function Distribution({ m, rows, f, show }: { m: Metric; rows: BridgeNoteRow[]; f: Filter; show: (x: number) => string }) {
  const [, setParams] = useSearchParams();
  const kept = applyFilter(rows, { ...f, [m.key]: undefined });
  if (!kept.length) return null;
  const values = kept.map((r) => r[m.key]);
  const counts = binCounts(values, m.edges);
  const chosen = m.buckets.findIndex((b) => b.key === f[m.key]);
  const pick = (i: number) =>
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      if (i === chosen) next.delete(m.key);
      else next.set(m.key, m.buckets[i].key);
      next.delete("page");
      return next;
    });
  return (
    <Histogram
      title={m.key === "paths" ? "Paths" : "Spread"}
      note={`median ${show(median(values))}, top ${show(Math.max(...values))}`}
      bins={m.buckets.map((b, i): Bin => ({ label: b.label, range: b.range, count: counts[i] }))}
      unit={["note", "notes"]}
      ramp={m.key}
      chosen={chosen < 0 ? null : chosen}
      onPick={pick}
    />
  );
}

// A cell shaded as the bar of its value's bucket in the histogram.
const shade = (m: Metric, r: BridgeNoteRow) => {
  const i = bucketOf(m, r);
  return { background: `var(--${m.key}-${i})`, color: `var(--${m.key}-ink-${i})`, fontWeight: 600 };
};

// A fraction, set as in print.
const Frac = ({ top, bottom }: { top: ReactNode; bottom: ReactNode }) => (
  <span className="frac">
    <span>{top}</span>
    <span>{bottom}</span>
  </span>
);

// What the two values mean, closed until asked for.
// The four kinds, from which of the two values are high.
const KINDS: { name: S["BridgeNote"]["kind"]; paths: boolean; spread: boolean; says: string }[] = [
  { name: "Crossroads", paths: true, spread: true, says: "Several topics meet here, and many routes depend on it. Keep it in good shape." },
  {
    name: "Gateway",
    paths: true,
    spread: false,
    says: "Rooted in its own topic, but its few links out carry many routes. Another link between those topics would help.",
  },
  { name: "Border town", paths: false, spread: true, says: "Sits between topics, but most routes go other ways. A good place to look for new connections." },
  { name: "Side street", paths: false, spread: false, says: "A small way out of its topic that few routes use." },
];

// Where high starts, from the API: the same percentile for both values.
function highText(data?: S["BridgeNotes"]): string {
  const c = data?.cutoffs;
  if (!data || !c) return "A value is high when it is in the top quarter of all bridge notes' values.";
  const highPaths = data.rows.filter((r) => r.paths >= c.paths).length;
  const highSpread = data.rows.filter((r) => r.spread >= c.spread).length;
  return (
    `A value is high at or above the ${c.percentile}th percentile of all bridge notes' values: Paths from ` +
    `${+(100 * c.paths).toFixed(2)}% (${highPaths} notes), Spread from ${c.spread.toFixed(2)} (${highSpread} notes). ` +
    "Notes with the same value are all high or all not, so a group can be more than a quarter."
  );
}

function HowToRead() {
  return (
    <details className="how-to-read">
      <summary>How to read Paths and Spread</summary>
      <p>A bridge note links to a note of another topic. The list is ranked by Paths.</p>
      <dl>
        <dt>Paths (betweenness): how much depends on this note</dt>
        <dd>
          <p>
            The share of shortest routes between two other notes that pass through it. High: without it, parts of your vault
            would be further apart. Near 0%: routes go around it, or it sits at the edge.
          </p>
          <p className="formula" aria-label="Paths of v equals the sum over pairs s, t of sigma s t of v over sigma s t, divided by (n minus 1)(n minus 2) over 2">
            Paths(<var>v</var>) ={" "}
            <Frac top={<>Σ<sub>s,t</sub> σ<sub>st</sub>(<var>v</var>) / σ<sub>st</sub></>} bottom={<>(<var>n</var> − 1)(<var>n</var> − 2) / 2</>} />
          </p>
          <p className="muted">
            σ<sub>st</sub>: shortest routes between notes <var>s</var> and <var>t</var>; σ<sub>st</sub>(<var>v</var>): those
            through <var>v</var>; <var>n</var>: notes with a link. The bottom is the number of pairs of other notes.
          </p>
        </dd>
        <dt>Spread (participation coefficient): how evenly its links are shared between topics</dt>
        <dd>
          <p>0: all in one topic. An even split gives 0.50 over two topics, 0.67 over three, 0.75 over four.</p>
          <p className="formula" aria-label="Spread of v equals 1 minus the sum over topics t of (k v t over k v) squared">
            Spread(<var>v</var>) = 1 − Σ<sub>t</sub> (
            <Frac top={<><var>k</var><sub>v,t</sub></>} bottom={<><var>k</var><sub>v</sub></>} />)<sup>2</sup>
          </p>
          <p className="muted">
            <var>k</var><sub>v,t</sub>: notes it links to in topic <var>t</var>, the counts in From and To; <var>k</var>
            <sub>v</sub>: their total. Psychology, 10 and 1: 1 − (10/11)² − (1/11)² = 0.17.
          </p>
        </dd>
      </dl>
    </details>
  );
}

// The four kinds, where high starts, and how many notes are of each; closed until asked for.
function Kinds({ data }: { data?: S["BridgeNotes"] }) {
  return (
    <details className="how-to-read">
      <summary>Kinds of bridge: Crossroads, Gateway, Border town, Side street</summary>
      <p>Together the two values make four kinds of bridge, named like places on a road map.</p>
      <p>{highText(data)}</p>
      <table>
        <caption className="visually-hidden">What the two numbers say together</caption>
        <thead>
          <tr>
            <th scope="col">Kind</th>
            <th scope="col">Paths</th>
            <th scope="col">Spread</th>
            <th scope="col">What it says</th>
            {data ? <th scope="col" className="num">Notes</th> : null}
          </tr>
        </thead>
        <tbody>
          {KINDS.map((k) => (
            <tr key={k.name}>
              <td>
                <strong>{k.name}</strong>
              </td>
              <td>{k.paths ? "High" : "Low"}</td>
              <td>{k.spread ? "High" : "Low"}</td>
              <td>{k.says}</td>
              {data ? <td className="num">{data.rows.filter((r) => r.kind === k.name).length}</td> : null}
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

// The notes that connect topics, narrowed by the type and subtype in the URL.
export function BridgeNotes() {
  const q = useBridgeNotes();
  const [params] = useSearchParams();
  const f = readFilter(params);
  const detail = useDetail();
  return (
    <section>
      <p className="lede">The notes that connect separate topics, those most routes between notes depend on first. After each topic, the number of notes it is linked with there; click a row to see them.</p>
      <HowToRead />
      <Kinds data={q.data} />
      <QueryState query={q}>
        {(b) => {
          if (b.error) return <ErrorBox error={new Error(`${b.error}. Bridge notes need the Graph Data Science plugin.`)} />;
          const shown = applyFilter(b.rows, f);
          const open = b.rows.find((r) => r.path === detail.path);
          const several = b.rows.filter((r) => r.connects.length > 1).length; // and its own topic
          return (
            <>
              <p className="muted" role="status" aria-label="Bridge notes">
                {b.rows.length} bridge {b.rows.length === 1 ? "note" : "notes"} · {several} {several === 1 ? "connects" : "connect"} three or more topics
              </p>
              {b.rows.length ? <FilterBar defs={FILTERS} rows={b.rows} f={f} /> : null}
              <div className="bridge-charts">
                <Distribution m={PATHS} rows={b.rows} f={f} show={pct} />
                <Distribution m={SPREAD} rows={b.rows} f={f} show={(x) => x.toFixed(2)} />
              </div>
              <DataTable
                rows={shown}
                columns={columns}
                rowKey={(r) => r.path}
                caption="Bridge notes"
                pageSize={PAGE_SIZE}
                empty={b.rows.length ? "No bridge notes match these filters." : "No note links to another topic yet."}
                onRowClick={(r) => detail.open(r.path)}
              />
              {open ? <BridgeDetail key={open.path} row={open} rows={b.rows} onOpen={detail.open} onClose={detail.close} /> : null}
            </>
          );
        }}
      </QueryState>
    </section>
  );
}
