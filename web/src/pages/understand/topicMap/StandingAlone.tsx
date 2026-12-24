import { Link } from "react-router";
import { Count } from "../../../components/Count";
import type { S } from "../../../api/client";
import { topicUrl } from "../../../topics";
import { linkedKeys } from "./topicMapLayout";
import { count } from "./text";

// The topics with no link to another, which the map leaves out.
export function StandingAlone({ map }: { map: S["TopicMap"] }) {
  const linked = linkedKeys(map.edges);
  const alone = map.topics.filter((t) => !linked.has(t.key));
  if (!alone.length) return null;
  return (
    <section className="map-alone" aria-labelledby="standing-alone">
      <h3 id="standing-alone">
        Standing alone <span className="muted">· <Count n={alone.length} one="topic" /> with no links to other topics</span>
      </h3>
      <ul>
        {alone.map((t) => (
          <li key={t.key}>
            <Link to={topicUrl(t.key)}>{t.label}</Link> <span className="muted">{count(t.size, "note")}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
