import { LABELS } from "../LabelMark";
import type { TerritoryData } from "./territoryLayout";

// What the map draws, and only that: no Artifact entry on a map without an Artifact dot.
export function TerritoryLegend({ data, dashed, muted, sizes }: {
  data: TerritoryData;
  dashed: string; // what a dashed line is
  muted?: string; // what a grey area is, when they show
  sizes?: { what: string; dots: { count: string; radius: number }[] }; // what a dot's size is, with examples
}) {
  const types = LABELS.filter((l) => data.dots.some((d) => d.label === l));
  return (
    <ul className="territory-legend" aria-label="Legend">
      <li><span className="key-topic" aria-hidden="true" />Topic</li>
      {data.provinces.some((p) => !p.muted && p.name !== null) ? <li><span className="key-subtopic" aria-hidden="true" />Subtopic</li> : null}
      {types.map((l) => <li key={l}><span className={`key-dot label-${l.toLowerCase()}`} aria-hidden="true" />{l}</li>)}
      {sizes ? (
        <li>
          {sizes.dots.map((d) => (
            <span key={d.count} className="key-size">
              <span style={{ width: 2 * d.radius, height: 2 * d.radius }} aria-hidden="true" />
              {d.count}
            </span>
          ))}
          {sizes.what}
        </li>
      ) : null}
      {data.lines.some((l) => l.kind === "solid") ? <li><span className="key-solid" aria-hidden="true" />Typed relation</li> : null}
      {data.lines.some((l) => l.kind === "dashed") ? <li><span className="key-dashed" aria-hidden="true" />{dashed}</li> : null}
      {muted ? <li><span className="key-nearby" aria-hidden="true" />{muted}</li> : null}
    </ul>
  );
}
