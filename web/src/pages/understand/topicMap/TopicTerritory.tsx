import { type CSSProperties, useEffect, useMemo, useRef } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router";
import type { S } from "../../../api/client";
import { useBridgeNotes, useTopicMap } from "../../../api/hooks";
import { AreaFacts } from "../../../components/territory/AreaFacts";
import { keysOf, provinceId } from "../../../components/territory/areas";
import { TerritoryLegend } from "../../../components/territory/TerritoryLegend";
import { type Area, TerritoryMap } from "../../../components/territory/TerritoryMap";
import type { TerritoryData } from "../../../components/territory/territoryLayout";
import { placeLabel } from "../../../sections";
import { topicOf, topicUrl } from "../../../topics";
import { EdgePanel } from "./EdgePanel";
import { Splitter, usePanelWidth } from "./Splitter";
import { count, edgeId } from "./text";
import { topicTerritory } from "./territoryData";

type Topic = S["Topic"];

// The card about a topic or subtopic of the map, and what a click on it does.
function About({ area, data, topic, clusters, picked }: { area: Area; data: TerritoryData; topic: Topic; clusters: S["TopicClusters"]; picked: boolean }) {
  const keys = keysOf(data, area);
  const whole = clusters.topics.find((t) => t.key === keys.topic);
  const isTopic = keys.subtopic === undefined;
  const own = keys.topic === topic.key;
  const click = !own ? "Click to open this topic." : isTopic ? "This topic." : picked ? "Click to list all its topic's notes again." : "Click to list only these notes.";
  return (
    <>
      <AreaFacts name={keys.name} parent={isTopic ? undefined : whole?.label} about={isTopic ? whole : whole?.subtopics.find((s) => s.key === keys.subtopic)} />
      {own ? null : <span>{count(keys.count, "note")} linked with {topic.label}.</span>}
      <span className="muted">{!own && !isTopic ? `Click to open ${whole?.label}.` : click}</span>
    </>
  );
}

// A topic's page's map: its subtopics and notes, and the topics it is linked to. `subtopic` is the
// one the page's list is narrowed to: a key, null for the notes in none, undefined for them all.
export function TopicTerritory({ topic, clusters, subtopic, onSubtopic }: {
  topic: Topic;
  clusters: S["TopicClusters"];
  subtopic: string | null | undefined;
  onSubtopic: (key: string | null | undefined) => void;
}) {
  const [mapQuery, bridgeQuery] = [useTopicMap(), useBridgeNotes()];
  const [params, setParams] = useSearchParams();
  const [panelWidth, setPanelWidth] = usePanelWidth();
  const root = useRef<HTMLElement>(null);
  const navigate = useNavigate();
  const location = useLocation();
  const map = mapQuery.data?.error ? undefined : mapQuery.data;
  const bridges = bridgeQuery.data?.error ? undefined : bridgeQuery.data?.rows;
  const data = useMemo(() => (map && bridges ? topicTerritory(topic, clusters, map, bridges) : undefined), [topic, clusters, map, bridges]);

  // The open line is in the URL, addressed by any note of each of its two topics.
  const [a, b] = ["edge_a", "edge_b"].map((k) => (params.get(k) ? topicOf(clusters, params.get(k)!)?.key : undefined));
  const selected = map?.edges.find((e) => ((e.a === a && e.b === b) || (e.a === b && e.b === a)) && data?.lines.some((l) => l.id === edgeId(e)));
  const change = (e: S["TopicEdge"] | null) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        for (const [k, v] of [["edge_a", e?.a], ["edge_b", e?.b]] as const) v ? next.set(k, v) : next.delete(k);
        return next;
      },
      { replace: !e, preventScrollReset: true },
    );
  const picked = useRef(false);
  const select = (id: string) => {
    picked.current = true;
    change(selected && edgeId(selected) === id ? null : (map?.edges.find((e) => edgeId(e) === id) ?? null));
  };
  const close = () => {
    if (selected && root.current?.querySelector(".map-panel")?.contains(document.activeElement)) {
      const marks = [...root.current.querySelectorAll<HTMLElement>("[data-line]")];
      marks.find((m) => m.dataset.line === edgeId(selected))?.focus(); // where the panel was opened from
    }
    change(null);
  };
  // In a narrow window the panel is under the map: bring it into view when a line is picked.
  useEffect(() => {
    const panel = picked.current ? root.current?.querySelector(".map-panel") : null;
    picked.current = false;
    if (panel && panel.getBoundingClientRect().top > window.innerHeight - 120) panel.scrollIntoView({ block: "center" });
  }, [selected]);
  const onEscape = useRef(close);
  onEscape.current = close;
  const open = !!selected;
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !(e.target instanceof HTMLInputElement && e.target.type === "search")) onEscape.current();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  const pick = (area: Area) => {
    const keys = keysOf(data!, area);
    if (keys.topic !== topic.key) navigate(topicUrl(keys.topic));
    else onSubtopic(keys.subtopic === subtopic ? undefined : keys.subtopic);
  };
  const here = placeLabel(location.pathname);
  const linked = data ? data.continents.length - 1 : 0;
  const failed = [mapQuery, bridgeQuery].find((q) => q.error || q.data?.error);
  return (
    <section className="topic-map" aria-labelledby="topic-map" ref={root}>
      <h3 id="topic-map">Map</h3>
      <p className="muted">
        Click a dot{linked ? " or a linked topic" : ""} to open it
        {topic.subtopics.length ? ", a subtopic to list only its notes" : ""}
        {linked ? ", or a number to read the note pairs behind it" : ""}.
      </p>
      <div className="map-row" style={{ "--panel-width": `${panelWidth}px` } as CSSProperties}>
        <div className="map-main">
          <div className="map-view">
            {data ? (
              <>
                <TerritoryMap
                  data={data}
                  label={`Map of the ${count(topic.size, "note")} in this topic and ${count(linked, "linked topic")}`}
                  selectedArea={subtopic === undefined ? null : { province: provinceId(topic.key, subtopic) }}
                  onSelectArea={pick}
                  aboutArea={(area) => <About area={area} data={data} topic={topic} clusters={clusters} picked={subtopic !== undefined && keysOf(data, area).subtopic === subtopic} />}
                  selectedLine={selected ? edgeId(selected) : null}
                  onSelectLine={select}
                  linkState={here ? { from: { label: here, to: location.pathname + location.search } } : undefined}
                />
                <TerritoryLegend data={data} dashed="Linked note pairs" />
              </>
            ) : failed ? (
              <div className="map-blank" role="alert">
                <p>Couldn’t load the map: {failed.error?.message ?? failed.data?.error}</p>
                <button type="button" className="refresh" onClick={() => [mapQuery, bridgeQuery].forEach((q) => q.refetch())}>
                  Retry
                </button>
              </div>
            ) : (
              <p className="map-blank" role="status">
                <span className="map-spinner" aria-hidden="true" /> Loading the map…
              </p>
            )}
          </div>
          {data && !linked ? <p className="muted">This topic has no links to other topics.</p> : null}
        </div>
        {map && selected ? (
          <>
            <Splitter width={panelWidth} onChange={setPanelWidth} />
            <EdgePanel map={map} edge={selected} matrix={false} onClose={close} />
          </>
        ) : null}
      </div>
    </section>
  );
}
