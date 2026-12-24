import { Link } from "react-router";
import { Count } from "../../../components/Count";
import type { S } from "../../../api/client";
import { topicUrl } from "../../../topics";
import { linkedKeys } from "./topicMapLayout";

// The topics with no link to another, which the map leaves out, and the notes in no topic.
export function StandingAlone({ map, clusters: c }: { map: S["TopicMap"]; clusters: S["TopicClusters"] }) {
  const linked = linkedKeys(map.edges);
  const alone = map.topics.filter((t) => !linked.has(t.key));
  return (
    <section className="map-alone" aria-labelledby="standing-alone">
      <header>
        <h3 id="standing-alone">
          Standing alone <span className="muted">· <Count n={alone.length} one="topic" /> with no links to other topics</span>
        </h3>
        <p className="muted">
          <Count n={c.in_small_groups} one="note" /> in <Count n={c.small_groups} one="small group" /> ·{" "}
          <Link to="/evaluate/orphans?empty=1"><Count n={c.no_links} one="note" /> without links</Link>
        </p>
      </header>
      {alone.length ? (
        <ul>
          {alone.map((t) => (
            <li key={t.key}>
              <Link to={topicUrl(t.key)}>{t.label}</Link> <span className="muted">{t.size}</span>
              <p className="muted">No links to other topics</p>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
