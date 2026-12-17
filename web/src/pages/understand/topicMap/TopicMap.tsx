import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import type { S } from "../../../api/client";
import { useTopicMap } from "../../../api/hooks";
import { topicOf, topicUrl } from "../../../topics";
import { EdgePanel } from "./EdgePanel";
import { MapView } from "./MapView";
import { MatrixLegend, MatrixView } from "./MatrixView";
import { Splitter, usePanelWidth } from "./Splitter";
import { StandingAlone } from "./StandingAlone";
import { count, edgeId, touches } from "./text";
import { around, type Order, type Weight } from "./topicMapLayout";

const MAX_MIN_PAIRS = 10;
const WEIGHTS: [Weight, string][] = [["pairs", "Note pairs"], ["normalized", "Normalized"]];
const ORDERS: [Order, string][] = [["neighbours", "By neighbours"], ["size", "By size"], ["az", "A–Z"]];
const VIEWS: ["map" | "matrix", string][] = [["map", "Map"], ["matrix", "Matrix"]];

// The settings, kept in the URL; a default is left out of it.
const DEFAULTS = { view: "map", weight: "pairs", min: "1", sub: "1", order: "neighbours", hide: "0" };
type Setting = keyof typeof DEFAULTS;
// On a topic's page there are no controls, so nothing left in the URL applies.
const FIXED = { view: "map", weight: "pairs", min: 1, sub: true } as const;

function useSettings() {
  const [params, setParams] = useSearchParams();
  const one = <T extends string>(key: Setting, options: [T, string][]): T =>
    options.find(([v]) => v === params.get(key))?.[0] ?? (DEFAULTS[key] as T);
  const change = (values: Partial<Record<Setting | "edge_a" | "edge_b" | "focus", string | null>>, replace = true) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        for (const [k, v] of Object.entries(values)) {
          if (v === null || v === DEFAULTS[k as Setting]) next.delete(k);
          else next.set(k, v);
        }
        return next;
      },
      { replace, preventScrollReset: true },
    );
  return {
    view: one("view", VIEWS),
    weight: one("weight", WEIGHTS),
    order: one("order", ORDERS),
    min: Math.min(MAX_MIN_PAIRS, Math.max(1, Math.floor(Number(params.get("min"))) || 1)),
    sub: params.get("sub") !== "0",
    hide: params.get("hide") === "1",
    edge: [params.get("edge_a"), params.get("edge_b")],
    focus: params.get("focus"),
    change,
  };
}

function Segmented<T extends string>({ label, options, value, onChange }: { label: string; options: [T, string][]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="segmented" role="group" aria-label={label}>
      {options.map(([v, text]) => (
        <button key={v} type="button" aria-pressed={v === value} onClick={() => onChange(v)}>
          {text}
        </button>
      ))}
    </div>
  );
}

function Check({ label, on, onChange }: { label: string; on: boolean; onChange: (on: boolean) => void }) {
  return (
    <label className="toggle">
      <input type="checkbox" checked={on} onChange={(e) => onChange(e.target.checked)} />
      {label}
    </label>
  );
}

// How the topics relate, above their table: a map or a matrix, and what joins the two selected ones.
// With `only`, a topic's key, as on its page: the map of that topic and those it is linked to.
export function TopicMap({ clusters, only }: { clusters: S["TopicClusters"]; only?: string }) {
  const q = useTopicMap();
  const settings = useSettings();
  const s = only ? { ...settings, ...FIXED } : settings;
  const [zoom, setZoom] = useState(1); // of the map; kept while the matrix shows
  const [panelWidth, setPanelWidth] = usePanelWidth();
  const root = useRef<HTMLElement>(null);
  const navigate = useNavigate();
  const all = q.data && !q.data.error ? q.data : undefined;
  const map = useMemo(() => (all && only ? around(all, only) : all), [all, only]);

  // An edge is addressed by any note of each of its topics. The map shows no edge below Min pairs.
  const [a, b] = s.edge.map((note) => (note ? topicOf(clusters, note)?.key : undefined));
  const found = a && b ? map?.edges.find((e) => (e.a === a && e.b === b) || (e.a === b && e.b === a)) : undefined;
  // Focus: the map shows one topic's own edges. It is addressed the same way, and the matrix has none.
  const focusKey = only ?? (s.focus ? topicOf(clusters, s.focus)?.key : undefined);
  const focus = s.view === "map" && focusKey && map?.edges.some((e) => touches(e, focusKey)) ? focusKey : undefined;
  const selected = found && (s.view === "matrix" || (found.pairs >= s.min && (!focus || touches(found, focus)))) ? found : undefined;

  const close = () => {
    const inPanel = root.current?.querySelector(".map-panel")?.contains(document.activeElement);
    if (selected && inPanel) {
      const marks = [...(root.current?.querySelectorAll<HTMLElement>("[data-edge]") ?? [])];
      marks.find((m) => m.dataset.edge === edgeId(selected))?.focus(); // where the panel was opened from
    }
    s.change({ edge_a: null, edge_b: null });
  };
  const select = (e: S["TopicEdge"] | null) => {
    if (!e) {
      if (selected) close();
    } else if (e !== selected) {
      picked.current = true;
      s.change({ edge_a: e.a, edge_b: e.b }, false);
    }
  };
  const focusOn = (key: string | null) => {
    if (only) {
      if (key) navigate(topicUrl(key));
      return;
    }
    const left = focus;
    const keep = !key || (selected && touches(selected, key)); // the panel stays if its edge still shows
    s.change({ focus: key, ...(keep ? {} : { edge_a: null, edge_b: null }) }, false);
    if (!key && left) {
      const marks = [...(root.current?.querySelectorAll<SVGElement>("[data-topic]") ?? [])];
      marks.find((m) => m.dataset.topic === left)?.focus();
    }
  };
  // In a narrow window the panel is under the map: bring it into view when an edge is picked.
  const picked = useRef(false);
  useEffect(() => {
    const panel = picked.current ? root.current?.querySelector(".map-panel") : null;
    picked.current = false;
    if (panel && panel.getBoundingClientRect().top > window.innerHeight - 120) panel.scrollIntoView({ block: "center" });
  }, [selected]);
  // Clears a selection the map would hide.
  const unlessHidden = (view: string, min: number) =>
    view === "map" && found && found.pairs < min ? { edge_a: null, edge_b: null } : {};

  // Esc closes the panel first, then leaves the focus.
  const escape = () => (selected ? close() : focusOn(null));
  const onEscape = useRef(escape);
  onEscape.current = escape;
  const open = !!selected || (!!focus && !only);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !(e.target instanceof HTMLInputElement && e.target.type === "search")) onEscape.current();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  const sum = map?.summary;
  if (only && map && !map.edges.length) return <p className="muted">This topic has no links to other topics.</p>;
  return (
    <section className="topic-map" aria-labelledby="topic-map" ref={root}>
      {only ? <h3 id="topic-map">Linked topics</h3> : <h2 id="topic-map">Topic map</h2>}
      {only ? (
        <p className="muted">Click a linked topic to open it, or a line to read the note pairs behind it.</p>
      ) : (
        <p className="muted">
          How your topics relate to each other: which are linked, how strongly, and which stand alone. Click a topic to see
          only its own links, Shift-click it to open it, or click an edge to read the note pairs behind it.
        </p>
      )}
      {sum && !only ? (
        <p className="muted">
          {count(sum.topics, "topic")} · <strong>{count(sum.linked_pairs, "topic pair")} linked</strong> · {sum.possible_pairs - sum.linked_pairs} of{" "}
          {sum.possible_pairs} possible pairs have no link · {count(sum.standing_alone, "topic stands", "topics stand")} alone
        </p>
      ) : null}
      <div className="map-row" style={{ "--panel-width": `${panelWidth}px` } as React.CSSProperties}>
        <div className="map-main">
          {only ? null : (
            <fieldset className="map-toolbar" disabled={!map} aria-label="Topic map settings">
              <span>
                Edge weight
                <Segmented label="Edge weight" options={WEIGHTS} value={s.weight} onChange={(weight) => s.change({ weight })} />
              </span>
              {s.view === "map" ? (
                <>
                  <label>
                    Min pairs
                    <input
                      type="range"
                      min={1}
                      max={MAX_MIN_PAIRS}
                      value={s.min}
                      onChange={(e) => s.change({ min: e.target.value, ...unlessHidden("map", Number(e.target.value)) })}
                    />
                    <output>≥ {s.min}</output>
                  </label>
                  <Check label="Subtopics" on={s.sub} onChange={(on) => s.change({ sub: on ? "1" : "0" })} />
                </>
              ) : (
                <>
                  <span>
                    Order
                    <Segmented label="Order" options={ORDERS} value={s.order} onChange={(order) => s.change({ order })} />
                  </span>
                  <Check label="Hide topics with no links" on={s.hide} onChange={(on) => s.change({ hide: on ? "1" : "0" })} />
                </>
              )}
              <span className="map-views">
                <Segmented label="View" options={VIEWS} value={s.view} onChange={(view) => s.change({ view, ...unlessHidden(view, s.min) })} />
              </span>
            </fieldset>
          )}
          <div className="map-view">
            {q.isPending ? (
              <p className="map-blank" role="status">
                <span className="map-spinner" aria-hidden="true" /> Loading the topic map…
              </p>
            ) : !map ? (
              <div className="map-blank" role="alert">
                <p>Couldn’t load the topic map: {q.error?.message ?? q.data?.error}</p>
                <button type="button" className="refresh" onClick={() => q.refetch()}>
                  Retry
                </button>
              </div>
            ) : s.view === "matrix" ? (
              <>
                <MatrixView map={map} weight={s.weight} order={s.order} hide={s.hide} selected={selected} onSelect={select} />
                <MatrixLegend weight={s.weight} />
              </>
            ) : map.edges.length ? (
              <>
                <MapView map={map} weight={s.weight} min={s.min} subtopics={s.sub} selected={selected} onSelect={select} focus={focus} onFocus={focusOn} fixed={!!only} zoom={zoom} setZoom={setZoom} />
              </>
            ) : (
              <p className="map-blank">No topics are linked yet</p>
            )}
          </div>
          {map && s.view === "map" && !only ? <StandingAlone map={map} clusters={clusters} /> : null}
        </div>
        {all && selected ? (
          <>
            <Splitter width={panelWidth} onChange={setPanelWidth} />
            <EdgePanel map={all} edge={selected} matrix={s.view === "matrix"} onClose={close} />
          </>
        ) : null}
      </div>
    </section>
  );
}
