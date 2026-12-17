import { useId, useState } from "react";
import type { S } from "../../../api/client";
import { useTopicMapEdge } from "../../../api/hooks";
import { NoteLink } from "../../../components/NoteLink";
import { ErrorBox } from "../../../components/QueryState";
import { count } from "./text";

const FIRST_PAIRS = 7;
const SAME_TOPIC_RATIO = 3; // times the next strongest edge, to ask whether two topics are one
const SAME_TOPIC_PAIRS = 10;

// How many times stronger than the next edge this one is, when that suggests the two are one topic.
function standsOut(e: S["TopicEdge"], edges: S["TopicEdge"][]): { times: number; next: number } | null {
  const next = edges[1]?.pairs;
  if (edges[0] !== e || !next || e.pairs < SAME_TOPIC_PAIRS || e.pairs < SAME_TOPIC_RATIO * next) return null;
  return { times: Math.floor(e.pairs / next), next };
}

function Pairs({ pairs }: { pairs: S["TopicPair"][] }) {
  const [all, setAll] = useState(false);
  const typed = pairs.filter((p) => p.kind === "relation").length; // they come first, and always show
  const shown = all ? pairs : pairs.slice(0, Math.max(FIRST_PAIRS, typed));
  return (
    <>
      <table className="map-pairs">
        <caption className="visually-hidden">Note pairs</caption>
        <thead>
          <tr>
            <th scope="col">From</th>
            <th scope="col">Relation</th>
            <th scope="col">To</th>
          </tr>
        </thead>
        <tbody>
          {shown.map((p) => (
            <tr key={`${p.source.path}~${p.target.path}`}>
              <td>
                <NoteLink path={p.source.path} showLabel={false} />
              </td>
              <td className={`pair-kind ${p.kind}`} title={p.both_ways ? "Linked both ways" : undefined}>
                {p.relations.length ? p.relations.join(", ") : "link"}
              </td>
              <td>
                <NoteLink path={p.target.path} showLabel={false} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {shown.length < pairs.length ? (
        <button type="button" className="link-button" onClick={() => setAll(true)}>
          Show all {pairs.length} pairs →
        </button>
      ) : null}
    </>
  );
}

function Detail({ d, split }: { d: S["TopicEdgeDetail"]; split: boolean }) {
  const top = d.subtopic_pairs[0]?.count ?? 1;
  return (
    <>
      {split ? (
        <section>
          <h3>Where it connects · subtopic pairs</h3>
          <ul className="map-bars">
            {d.subtopic_pairs.map((p) => (
              <li key={`${p.a.key}~${p.b.key}`}>
                <span>
                  {p.a.label} ↔ {p.b.label}
                </span>
                <span className="num">{p.count}</span>
                <span className="map-bar" aria-hidden="true">
                  <span style={{ width: `${(100 * p.count) / top}%` }} />
                </span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      <section>
        <h3>Bridge notes · in the most pairs</h3>
        <ul className="map-bridges">
          {d.bridges.map((b) => (
            <li key={b.path}>
              <NoteLink path={b.path} label={b.label} />
              <span className="muted" title={count(b.count, "pair")}>
                {b.count}
              </span>
            </li>
          ))}
        </ul>
      </section>
      <section>
        <h3>Note pairs · typed relations first</h3>
        <Pairs pairs={d.pairs} />
      </section>
    </>
  );
}

// What joins two topics. The title and numbers come with the map; the lists are fetched when it opens.
export function EdgePanel({ map, edge: e, matrix, onClose }: { map: S["TopicMap"]; edge: S["TopicEdge"]; matrix: boolean; onClose: () => void }) {
  const id = useId();
  const q = useTopicMapEdge(e.a, e.b);
  const [a, b] = [e.a, e.b].map((k) => map.topics.find((t) => t.key === k)!);
  const alike = standsOut(e, map.edges);
  const stats: [string, string | number][] = [
    [e.pairs === 1 ? "note pair" : "note pairs", e.pairs],
    [e.relationships === 1 ? "relationship" : "relationships", e.relationships],
    ...(matrix ? [["normalized", e.normalized.toFixed(2)] as [string, string]] : []),
  ];
  return (
    <aside className="map-panel" aria-labelledby={id}>
      <header>
        <div>
          <p className="map-panel-kind">Topic edge</p>
          <h2 id={id}>
            {a.label} ↔ {b.label}
          </h2>
        </div>
        <button type="button" className="dialog-close" aria-label="Close topic edge panel" onClick={onClose}>
          ✕
        </button>
      </header>
      <dl className="map-stats">
        {stats.map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <p className="map-kinds">
        <span className={e.by_kind.relation ? "typed" : undefined}>{e.by_kind.relation} typed</span> · {e.by_kind.frontmatter} frontmatter ·{" "}
        {count(e.by_kind.link, "link")}
      </p>
      {alike ? (
        <p className="map-callout">
          {alike.times}× stronger than the next edge ({count(alike.next, "pair")}). These two may be one topic: compare at a lower gamma.
        </p>
      ) : null}
      {q.isError ? (
        <ErrorBox error={q.error} />
      ) : q.data ? (
        <Detail key={`${e.a}~${e.b}`} d={q.data} split={a.subtopics.length + b.subtopics.length > 0} />
      ) : (
        <div className="map-skeleton" role="status" aria-label="Loading the note pairs">
          {[0, 1, 2, 3, 4].map((i) => (
            <span key={i} />
          ))}
        </div>
      )}
    </aside>
  );
}
