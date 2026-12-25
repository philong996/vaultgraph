import { type CSSProperties, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";
import type { S } from "../../../api/client";
import { useBridgeNotes, useEdgeList, useNoteList, useTopicMap } from "../../../api/hooks";
import { AreaFacts } from "../../../components/territory/AreaFacts";
import { keysOf, provinceId } from "../../../components/territory/areas";
import { dotRadius, layersFrom, linksAmong } from "../../../components/territory/noteLinks";
import { TerritoryLegend } from "../../../components/territory/TerritoryLegend";
import { type Area, type NotePicking, TerritoryMap } from "../../../components/territory/TerritoryMap";
import type { TerritoryData } from "../../../components/territory/territoryLayout";
import { noteName } from "../../../names";
import { placeLabel } from "../../../sections";
import { topicOf, topicUrl } from "../../../topics";
import { EdgePanel } from "./EdgePanel";
import { Splitter, usePanelWidth } from "./Splitter";
import { count, edgeId } from "./text";
import { topicTerritory } from "./territoryData";

type Topic = S["Topic"];

const HOPS = [1, 2, 3];
const SIZES = { what: "Links in this topic", dots: [[1, "1"], [10, "10"], [30, "30+"]].map(([n, count]) => ({ count: String(count), radius: dotRadius(Number(n)) })) };
const HELP = "topic-map-help";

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

  // The note whose links are drawn: at first the one the topic is named after; null for none.
  const [picked, setPicked] = useState<string | null>(topic.key);
  const [hops, setHops] = useState(1);
  const start = picked && data?.dots.some((d) => d.id === picked) ? picked : null; // a sync can take it off the map
  const [edgeQuery, noteQuery] = [useEdgeList(), useNoteList()];
  const links = useMemo(() => (data && edgeQuery.data ? linksAmong(data.dots.map((d) => d.id), edgeQuery.data) : undefined), [data, edgeQuery.data]);
  const layers = useMemo(() => (links && start ? layersFrom(start, links, hops) : undefined), [links, start, hops]);
  const linksOf = useMemo(() => new Map(topic.notes.map((n) => [n.path, n.links])), [topic]);
  const wordsOf = useMemo(() => new Map(noteQuery.data?.map((n) => [n.path, n.words])), [noteQuery.data]);
  const notes = useMemo((): NotePicking => ({
    radius: (id) => (linksOf.has(id) ? dotRadius(linksOf.get(id)!) : undefined),
    facts: (id) => [
      linksOf.has(id) ? `${count(linksOf.get(id)!, "link")} in this topic` : null,
      wordsOf.has(id) ? count(wordsOf.get(id)!, "word") : null,
    ].filter(Boolean).join(" · "),
    selected: start,
    reached: layers?.distance ?? null,
    lines: layers?.lines ?? [],
    onPick: (id) => setPicked(id === start ? null : id),
    onEmpty: () => setPicked(null),
    help: HELP,
  }), [linksOf, wordsOf, start, layers]);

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
  const lineClicked = useRef(false);
  const select = (id: string) => {
    lineClicked.current = true;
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
    const panel = lineClicked.current ? root.current?.querySelector(".map-panel") : null;
    lineClicked.current = false;
    if (panel && panel.getBoundingClientRect().top > window.innerHeight - 120) panel.scrollIntoView({ block: "center" });
  }, [selected]);
  // Esc goes back one step at a time: it clears the note, then closes the panel.
  const escape = () => (start ? setPicked(null) : close());
  const onEscape = useRef(escape);
  onEscape.current = escape;
  const open = !!selected || !!start;
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !(e.target instanceof HTMLInputElement && e.target.type === "search")) onEscape.current();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  // With no note selected, the hops are the topic's own note's.
  const pickHops = (n: number) => {
    setHops(n);
    if (!start) setPicked(topic.key);
  };
  const pick = (area: Area) => {
    const keys = keysOf(data!, area);
    if (keys.topic !== topic.key) navigate(topicUrl(keys.topic));
    else onSubtopic(keys.subtopic === subtopic ? undefined : keys.subtopic);
  };
  const here = placeLabel(location.pathname);
  const linkState = here ? { from: { label: here, to: location.pathname + location.search } } : undefined;
  const linked = data ? data.continents.length - 1 : 0;
  const failed = [mapQuery, bridgeQuery].find((q) => q.error || q.data?.error);
  return (
    <section className="topic-map" aria-labelledby="topic-map" ref={root}>
      <div className="topic-map-head">
        <h3 id="topic-map">Map</h3>
        <div className="map-picked" role="status" aria-label="Note whose links are shown">
          {start ? (
            <>
              <span className="muted">Links of</span>
              <Link to={`/note?path=${encodeURIComponent(start)}`} state={linkState} title={noteName(start)}>{noteName(start)}</Link>
              <button type="button" aria-label="Hide the links" onClick={() => setPicked(null)}>✕</button>
            </>
          ) : null}
        </div>
        <div className="map-hops">
          <span className="muted" aria-hidden="true">Hops</span>
          <div className="segmented" role="group" aria-label="Hops">
            {HOPS.map((n) => <button key={n} type="button" aria-pressed={hops === n} onClick={() => pickHops(n)}>{n}</button>)}
          </div>
        </div>
      </div>
      <p className="muted" id={HELP}>
        Click a note to see its links, Shift+click to open it, or empty map to hide them.
        {topic.subtopics.length ? " Click a subtopic to list only its notes." : ""}
        {linked ? " Click a linked topic to open it, or a number to read the note pairs behind it." : ""}
      </p>
      {data && edgeQuery.error ? (
        <p role="alert">
          Couldn’t load the links between the notes. <button type="button" className="refresh" onClick={() => edgeQuery.refetch()}>Retry</button>
        </p>
      ) : null}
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
                  linkState={linkState}
                  notes={notes}
                />
                <TerritoryLegend data={data} dashed="Linked note pairs" sizes={SIZES} />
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
