import { Link } from "react-router";
import type { S } from "../../../api/client";
import { topicUrl } from "../../../topics";
import { count } from "./text";
import { linkedKeys } from "./topicMapLayout";

// The topics with no link to another, which the map leaves out, and the notes in no topic.
export function StandingAlone({ map, clusters: c }: { map: S["TopicMap"]; clusters: S["TopicClusters"] }) {
  const linked = linkedKeys(map.edges);
  const alone = map.topics.filter((t) => !linked.has(t.key));
  return (
    <section className="map-alone" aria-labelledby="standing-alone">
      <header>
        <h3 id="standing-alone">
          Standing alone <span className="muted">· {count(alone.length, "topic")} with no links to other topics</span>
        </h3>
        <p className="muted">
          {count(c.in_small_groups, "note")} in {count(c.small_groups, "small group")} ·{" "}
          <Link to="/evaluate/orphans?empty=1">{count(c.no_links, "note")} without links</Link>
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
