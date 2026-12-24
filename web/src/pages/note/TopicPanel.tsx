import { type ReactNode, useEffect, useMemo, useState } from "react";
import { Link, useLocation } from "react-router";
import type { S } from "../../api/client";
import { useBridgeNotes, useTopicMap } from "../../api/hooks";
import { bridgeNoteUrl, KINDS } from "../../bridgeNoteFilters";
import type { FromState } from "../../components/NoteLink";
import { Panel } from "../../components/Panel";
import { TerritoryLegend } from "../../components/territory/TerritoryLegend";
import { TerritoryMap } from "../../components/territory/TerritoryMap";
import { Toggle } from "../../components/Toggle";
import { placeLabel } from "../../sections";
import { topicUrl } from "../../topics";
import { count } from "../understand/topicMap/text";
import { AreaInfo } from "./AreaInfo";
import { type MapFilter, sameFilter } from "./mapFilter";
import { areaOf, filterOf, noteTerritory } from "./noteTerritory";

type NoteTopic = S["NoteTopic"];

function Stats({ topic }: { topic: NoteTopic }) {
  const facts = [
    [topic.subtopic ? "Topic › subtopic" : "Topic", [topic.topic.label, topic.subtopic?.label].filter(Boolean).join(" › ")],
    ["Links inside the topic", `${topic.links_inside} of ${topic.topic_links_inside}`],
    ["Links to other topics", `${topic.links_outside} of ${topic.topic_links_outside}`],
  ];
  return (
    <dl className="topic-stats">
      {facts.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}
    </dl>
  );
}

// A pair of topics, closed until it is clicked or its bridge is picked on the map.
function BridgeGroup({ name, links, picked, children }: { name: string; links: number; picked: boolean; children: ReactNode }) {
  const [open, setOpen] = useState(picked);
  useEffect(() => setOpen(picked), [picked]);
  return (
    <details className="bridge-group" open={open} onToggle={(e) => setOpen(e.currentTarget.open)} aria-current={picked || undefined}>
      <summary>
        <strong>{name}</strong> <span className="muted">{count(links, "link")}</span>
      </summary>
      <ul>{children}</ul>
    </details>
  );
}

// The note as a bridge: its kind, what that says, and its rank, as on the Bridge notes page, then
// each pair of topics it joins with the notes it is linked with there, a line each: name, subtype,
// their own kind, and any third topic they connect.
function BridgeSection({ linked, topic, picked }: { linked: S["LinkedNotes"]; topic: NoteTopic; picked: string | null }) {
  const location = useLocation();
  const rows = useBridgeNotes().data?.rows;
  const row = rows?.find((r) => r.path === linked.path);
  const here = placeLabel(location.pathname);
  const state: FromState | undefined = here ? { from: { label: here, to: location.pathname + location.search } } : undefined;
  if (!topic.bridges.length) return null;
  return (
    <section className="bridge-section" aria-label="Bridge">
      <header>
        <h3>
          Bridge{row ? `: ${row.kind}` : ""}{" "}
          {row ? <span className="muted">· rank {row.rank} of {rows!.length}</span> : null}
        </h3>
        <Link to={bridgeNoteUrl(linked.path)}>Details in Bridge notes</Link>
      </header>
      {row ? <p className="muted">{KINDS.find((k) => k.name === row.kind)?.says}</p> : null}
      {topic.bridges.map((b) => (
        <BridgeGroup key={b.topic.key} name={`${topic.topic.label} → ${b.topic.label}`} links={b.notes.length} picked={picked === b.topic.key}>
            {b.notes.flatMap((path) => {
              const n = linked.notes.find((x) => x.path === path);
              const other = rows?.find((r) => r.path === path);
              const also = other?.connects.filter((c) => c.topic.key !== topic.topic.key).map((c) => c.topic.label).join(", ");
              return n ? [
                <li key={path}>
                  <Link to={`/note?path=${encodeURIComponent(path)}`} state={state} title={n.title}>{n.title}</Link>
                  <span className={`bridge-subtype label-${(n.label ?? "").toLowerCase()}`}>{n.subtype ?? n.label}</span>
                  <span className="muted">{other?.kind}</span>
                  <span className="muted bridge-also" title={also}>{also ? `also connects ${also}` : ""}</span>
                </li>,
              ] : [];
            })}
        </BridgeGroup>
      ))}
    </section>
  );
}

// The note's links as a map: its topic and those the links reach as continents, subtopics as
// their provinces, each linked note a dot. A name on the map narrows the Linked notes list.
export function TopicPanel({ linked, topic, filter, onFilter }: {
  linked: S["LinkedNotes"];
  topic: NoteTopic;
  filter: MapFilter | null;
  onFilter: (f: MapFilter) => void;
}) {
  const location = useLocation();
  const data = useMemo(() => noteTerritory(linked, topic), [linked, topic]);
  const map = useTopicMap().data;
  const [nearby, setNearby] = useState(true);
  const [line, setLine] = useState<string | null>(null);
  const bridge = topic.bridges.find((b) => `b|${b.topic.key}` === line);
  const unmapped = linked.notes.filter((n) => !n.place).length;
  const here = placeLabel(location.pathname);
  return (
    <Panel
      title="Topic"
      flush
      actions={
        <>
          {topic.nearby.length ? <Toggle label="Show nearby topics" on={nearby} onChange={setNearby} /> : null}
          <Link to={topicUrl(topic.topic.key)}>Open topic</Link>
        </>
      }
    >
      <Stats topic={topic} />
      <TerritoryMap
        data={data}
        label={`Map of the ${data.dots.length} linked notes by topic and subtopic`}
        showMuted={nearby}
        selectedArea={filter ? areaOf(data, filter) : null}
        onSelectArea={(area) => onFilter(filterOf(data, area))}
        aboutArea={(area) => <AreaInfo area={area} data={data} place={topic} map={map} picked={sameFilter(filter, filterOf(data, area))} />}
        selectedLine={line}
        onSelectLine={(id) => setLine(id === line ? null : id)}
        linkState={here ? { from: { label: here, to: location.pathname + location.search } } : undefined}
      />
      <TerritoryLegend data={data} dashed="Bridge to another topic" muted={nearby && topic.nearby.length ? "Nearby topic or subtopic, no link to this note" : undefined} />
      {unmapped ? <p className="muted panel-pad">{unmapped} linked note{unmapped === 1 ? " is" : "s are"} in no topic, so not on the map.</p> : null}
      <BridgeSection linked={linked} topic={topic} picked={bridge?.topic.key ?? null} />
    </Panel>
  );
}
