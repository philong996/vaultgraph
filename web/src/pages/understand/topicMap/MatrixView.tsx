import { useMemo, useState } from "react";
import type { S } from "../../../api/client";
import { count, edgeId, edgeText } from "./text";
import { colourStep, linkedKeys, type Order, orderTopics, strongest, type Weight } from "./topicMapLayout";

type TopicEdge = S["TopicEdge"];

// Every topic against every other: a cell holds the weight of the edge between its row and column.
export function MatrixView({
  map,
  weight,
  order,
  hide,
  selected,
  onSelect,
}: {
  map: S["TopicMap"];
  weight: Weight;
  order: Order;
  hide: boolean;
  selected?: TopicEdge;
  onSelect: (e: TopicEdge) => void;
}) {
  const [over, setOver] = useState<{ row?: string; col?: string }>({}); // under the pointer or focused: both from a cell, one from a name
  const topics = useMemo(() => {
    const linked = linkedKeys(map.edges);
    return orderTopics(map.topics, map.edges, order).filter((t) => !hide || linked.has(t.key));
  }, [map, order, hide]);
  const edges = useMemo(() => new Map(map.edges.flatMap((e) => [[`${e.a}~${e.b}`, e], [`${e.b}~${e.a}`, e]])), [map]);
  const labels = new Map(map.topics.map((t) => [t.key, t.label]));
  const max = strongest(map.edges, weight);
  // The classes of a cell or a name in the row and the column to highlight.
  const mark = (row?: string, col?: string, more = "") =>
    [more, row && over.row === row ? "over-row" : "", col && over.col === col ? "over-col" : ""].filter(Boolean).join(" ") || undefined;

  return (
    <div className="map-scroll">
      <table className="topic-matrix" onMouseLeave={() => setOver({})} onBlur={() => setOver({})}>
        <caption className="visually-hidden">Links between topics: {weight === "pairs" ? "linked note pairs" : "normalized by topic size"}</caption>
        <thead>
          <tr>
            <th scope="col" onMouseEnter={() => setOver({})}>Topic</th>
            {topics.map((t) => (
              <th key={t.key} scope="col" className={mark(undefined, t.key)} onMouseEnter={() => setOver({ col: t.key })}>
                <span>{t.label}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {topics.map((row) => (
            <tr key={row.key}>
              <th scope="row" className={mark(row.key)} onMouseEnter={() => setOver({ row: row.key })}>
                {row.label} <span className="muted">{row.size}</span>
              </th>
              {topics.map((col) => {
                const enter = () => setOver({ row: row.key, col: col.key });
                if (row === col) {
                  return (
                    <td key={col.key} className={mark(row.key, col.key, "diagonal")} title={`${count(row.links_inside, "link")} inside ${row.label}`} onMouseEnter={enter}>
                      {row.links_inside}
                    </td>
                  );
                }
                const e = edges.get(`${row.key}~${col.key}`);
                if (!e) return <td key={col.key} className={mark(row.key, col.key, "no-edge")} onMouseEnter={enter} />;
                const text = edgeText(e, (k) => labels.get(k)!, weight === "normalized");
                return (
                  <td key={col.key} className={mark(row.key, col.key, `heat-${colourStep(e, weight, max)}`)} onMouseEnter={enter} onFocus={enter}>
                    <button type="button" data-edge={edgeId(e)} aria-pressed={selected === e} aria-label={text} title={text} onClick={() => onSelect(e)}>
                      {weight === "pairs" ? e.pairs : e.normalized.toFixed(2)}
                    </button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function MatrixLegend({ weight }: { weight: Weight }) {
  const steps = weight === "pairs" ? ["1", "2–3", "4–19", "20+"] : ["under 10%", "10–25%", "25–75%", "75% and more"];
  return (
    <ul className="map-legend" aria-label="How to read the matrix">
      <li>{weight === "pairs" ? "Linked note pairs" : "Share of the highest value"}</li>
      {steps.map((s, i) => (
        <li key={s}>
          <span className={`map-swatch heat-${i + 1}`} />
          {s}
        </li>
      ))}
      <li>
        <span className="map-swatch diagonal" />
        diagonal: links inside the topic
      </li>
      <li>Grey number after a name: notes in the topic</li>
    </ul>
  );
}
