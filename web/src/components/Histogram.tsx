import { useId, useState } from "react";

export interface Bin {
  label: string; // under the bar: "1–2%"
  range: string; // in the tooltip and the table: "1% to under 2%"
  count: number;
}

// The bin of a value: from one edge up to the next, the last open above.
export function binOf(v: number, edges: number[]): number {
  let i = edges.length - 1;
  while (i > 0 && v < edges[i]) i--;
  return i;
}

// How many values fall in each bin.
export function binCounts(values: number[], edges: number[]): number[] {
  const counts = edges.map(() => 0);
  for (const v of values) counts[binOf(v, edges)]++;
  return counts;
}

// Over the hovered bar, kept inside the plot at either end.
const tipPlace = (i: number, n: number) => {
  const at = `${(100 * (i + 0.5)) / n}%`;
  return i < 2 ? { left: 0 } : i >= n - 2 ? { right: 0 } : { left: at, transform: "translateX(-50%)" };
};

// A small bar chart of how values are spread, one bar per bin; hover a bar for its count.
// The same numbers are in a table for screen readers.
// `ramp` names CSS colours --<ramp>-0, --<ramp>-1, …, one per bin; without it the bars take the accent.
// `chosen` is a bin picked elsewhere (a filter): the others fade. With `onPick` a bar is clickable.
export function Histogram({
  title,
  note,
  bins,
  unit,
  ramp,
  chosen = null,
  onPick,
}: {
  title: string;
  note?: string;
  bins: Bin[];
  unit: [string, string];
  ramp?: string;
  chosen?: number | null;
  onPick?: (i: number) => void;
}) {
  const id = useId();
  const [shown, setShown] = useState<number | null>(null);
  const max = Math.max(1, ...bins.map((b) => b.count));
  const count = (n: number) => `${n} ${n === 1 ? unit[0] : unit[1]}`;
  return (
    <figure className="histogram" aria-labelledby={id}>
      <figcaption id={id}>
        <strong>{title}</strong>
        {note ? <span className="muted"> · {note}</span> : null}
      </figcaption>
      <div className="histogram-plot" aria-hidden="true" onMouseLeave={() => setShown(null)}>
        {shown === null ? (
          <span className="histogram-max muted">{max}</span>
        ) : (
          <span className="histogram-tip" style={tipPlace(shown, bins.length)}>
            <strong>{count(bins[shown].count)}</strong> · {bins[shown].range}
          </span>
        )}
        {bins.map((b, i) => (
          <div
            key={b.label}
            className={["histogram-bin", shown === i ? "shown" : "", chosen !== null && chosen !== i ? "faded" : "", onPick ? "pickable" : ""].join(" ").trim()}
            onMouseEnter={() => setShown(i)}
            onClick={onPick ? () => onPick(i) : undefined}
          >
            <span className="histogram-bar" style={{ height: `${(100 * b.count) / max}%`, ...(ramp ? { background: `var(--${ramp}-${i})` } : {}) }} />
          </div>
        ))}
      </div>
      <div className="histogram-axis muted" aria-hidden="true">
        {bins.map((b) => (
          <span key={b.label}>{b.label}</span>
        ))}
      </div>
      <table className="visually-hidden">
        <caption>{title}</caption>
        <thead>
          <tr>
            <th scope="col">Range</th>
            <th scope="col">Count</th>
          </tr>
        </thead>
        <tbody>
          {bins.map((b) => (
            <tr key={b.label}>
              <td>{b.range}</td>
              <td>{b.count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
