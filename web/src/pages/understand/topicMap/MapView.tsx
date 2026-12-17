import { arc, pie } from "d3-shape";
import { type KeyboardEvent, type RefObject, useLayoutEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import type { S } from "../../../api/client";
import { useTopicMapEdge } from "../../../api/hooks";
import { LABELS } from "../../../components/LabelMark";
import { topicUrl } from "../../../topics";
import { byType, count, edgeId, edgeText, touches } from "./text";
import { type Layout, layoutTopics, lineWidth, middle, packSubtopics, radius, RING, MAX_ZOOM, MIN_ZOOM, scaled, strongest, trimmed, type Weight } from "./topicMapLayout";
import { usePlaces } from "./usePlaces";
import { useZoom } from "./useZoom";

type MapTopic = S["MapTopic"];
type TopicEdge = S["TopicEdge"];

const TOP_SUBTOPICS = 3;

// What the pointer or the focus is on: a line of text, the notes by type of a topic or subtopic,
// and the largest subtopics of that topic (also for one of its subtopics).
type Info = { text: string; by_label?: Record<string, number>; largest?: S["MapSubtopic"][] };

const largest = (t: MapTopic) => t.subtopics.slice(0, TOP_SUBTOPICS); // they come largest first

const aboutTopic = (t: MapTopic): Info => ({
  text: `${t.label} · ${count(t.size, "note")} · ${count(t.links_inside, "link")} inside · ${t.links_outside} outside`,
  by_label: t.by_label,
  largest: largest(t),
});

// The same as a topic's name for screen readers.
function topicName(t: MapTopic): string {
  const types = byType(t.by_label).map(([l, n]) => `${n} ${l}`).join(", ");
  const subtopics = largest(t).map((s) => `${s.label} ${s.size}`).join(", ");
  return `${aboutTopic(t).text} · ${types}${subtopics ? ` · Largest subtopics: ${subtopics}` : ""}`;
}

// The notes by type, clockwise from 12 o'clock.
function Ring({ t, r }: { t: MapTopic; r: number }) {
  const slices = pie<string>().sort(null).value((l) => t.by_label[l] ?? 0)(LABELS.filter((l) => t.by_label[l]));
  const path = arc<(typeof slices)[number]>().innerRadius(r - Math.min(RING, r / 3)).outerRadius(r);
  return (
    <>
      {slices.map((s) => (
        <path key={s.data} className={`map-ring label-${s.data.toLowerCase()}`} d={path(s) ?? ""} />
      ))}
    </>
  );
}

// The subtopic at each end that carries most of the selected edge's pairs.
function useTopSubtopics(e?: TopicEdge): Map<string, string | null> {
  const top = useTopicMapEdge(e?.a, e?.b).data?.subtopic_pairs[0];
  return new Map(e && top ? [[e.a, top.a.key], [e.b, top.b.key]] : []);
}

// `top` is the key of the one to highlight; `onInfo` gets what to say about the subtopic under the pointer, null when there is none.
function Subtopics({ t, r, top, onInfo }: { t: MapTopic; r: number; top?: string | null; onInfo: (info: Info | null) => void }) {
  return (
    <>
      {packSubtopics(t.subtopics, r).map(({ subtopic: s, ...c }) => {
        const main = s.key === top;
        const text = `Subtopic · ${s.label} · ${count(s.size, "note")} · ${count(s.links_inside, "link")} inside${main ? " · carries most of this edge" : ""}`;
        return (
          <circle
            key={s.key}
            data-subtopic={s.label}
            className={`map-subtopic label-${(s.label_type ?? "none").toLowerCase()}${main ? " main" : ""}`}
            cx={c.x}
            cy={c.y}
            r={c.r}
            onMouseEnter={() => onInfo({ text, by_label: s.by_label, largest: largest(t) })}
            onMouseLeave={() => onInfo(null)}
          />
        );
      })}
    </>
  );
}

// The width of an element's inside, followed as it changes.
function useWidth(ref: RefObject<HTMLElement | null>): number {
  const [width, setWidth] = useState(0);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const measure = () => setWidth(el.clientWidth);
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [ref]);
  return width;
}

// Kept while the app is open, so going from Matrix back to Map doesn't lay the map out again.
const layouts = new WeakMap<S["TopicMap"], Layout>();

function layoutOf(map: S["TopicMap"], trim: boolean): Layout {
  const laid = () => layoutTopics(map.topics, map.edges);
  const known = layouts.get(map) ?? (trim ? trimmed(laid(), map.topics) : laid());
  layouts.set(map, known);
  return known;
}

// The topics as circles and their links as lines. Min pairs and the weight change the lines, never
// where the circles are.
export function MapView({
  map,
  weight,
  min,
  subtopics,
  selected,
  onSelect,
  focus,
  onFocus,
  fixed = false,
  zoom,
  setZoom,
}: {
  map: S["TopicMap"];
  weight: Weight;
  min: number;
  subtopics: boolean;
  selected?: TopicEdge;
  onSelect: (e: TopicEdge | null) => void;
  focus?: string; // the key of the one topic whose edges show
  onFocus: (key: string | null) => void;
  fixed?: boolean; // the map is only about the topic in focus, with no way back to all
  zoom: number;
  setZoom: (zoom: number) => void;
}) {
  const layout = layoutOf(map, fixed);
  const box = useRef<HTMLDivElement>(null);
  const frame = { width: useWidth(box), height: layout.height };
  const places = usePlaces(fixed && focus ? focus : "", layout, zoom, frame);
  const canvasAt = (k: number) => scaled(layout, k, places.area, frame);
  const canvas = canvasAt(zoom);
  const z = useZoom(box, canvasAt, zoom, setZoom);
  const place = (key: string) => canvas.to(places.at(key));
  const top = useTopSubtopics(selected);
  const [info, setInfo] = useState<Info | null>(null); // about what is under the pointer or focused
  const [hovered, setHovered] = useState<string | null>(null); // a topic's key
  const of = new Map(map.topics.map((t) => [t.key, t]));
  const label = (key: string) => of.get(key)!.label;
  const max = strongest(map.edges, weight);
  const navigate = useNavigate();
  const shown = map.edges.filter((e) => e.pairs >= min && (!focus || touches(e, focus)));
  const near = new Set(shown.flatMap((e) => [e.a, e.b]));
  const beside = new Set(shown.filter((e) => e.a === hovered || e.b === hovered).flatMap((e) => [e.a, e.b]));
  const size = (key: string) => radius(of.get(key)!.size) * zoom;
  const mid = (e: TopicEdge) => middle(place(e.a), size(e.a), place(e.b), size(e.b));
  const weightOf = (e: TopicEdge) => (weight === "pairs" ? String(e.pairs) : e.normalized.toFixed(2));
  // The panel takes room from the map: keep the edge it is about in view.
  useLayoutEffect(() => {
    const el = box.current;
    if (!el || !selected) return;
    const m = mid(selected);
    if (m.x < el.scrollLeft + 40 || m.x > el.scrollLeft + el.clientWidth - 40) el.scrollLeft = m.x - el.clientWidth / 2;
    if (m.y < el.scrollTop + 20 || m.y > el.scrollTop + el.clientHeight - 20) el.scrollTop = m.y - el.clientHeight / 2;
    // Only when another edge is picked: zooming and dragging may leave it.
  }, [selected]);
  const told = info ?? (focus ? aboutTopic(of.get(focus)!) : null); // with nothing pointed at, the topic in focus
  const leave = () => {
    setInfo(null);
    setHovered(null);
  };

  return (
    <div className="map-frame" onKeyDown={z.onKeyDown}>
      {focus && !fixed ? (
        <button type="button" className="map-back" onClick={() => onFocus(null)}>
          ← All topics
        </button>
      ) : null}
      <div className="map-controls">
        {places.anyMoved ? (
          <button type="button" className="map-reset" onClick={places.reset}>
            Reset layout
          </button>
        ) : null}
        <div className="map-zoom" role="group" aria-label="Zoom">
          <button type="button" aria-label="Zoom out" disabled={zoom <= MIN_ZOOM} onClick={z.zoomOut}>
            −
          </button>
          <button type="button" aria-label={`Zoom ${Math.round(zoom * 100)}%, back to 100%`} title="Back to 100%" onClick={z.reset}>
            {Math.round(zoom * 100)}%
          </button>
          <button type="button" aria-label="Zoom in" disabled={zoom >= MAX_ZOOM} onClick={z.zoomIn}>
            +
          </button>
        </div>
      </div>
      <div className="map-scroll fixed" ref={box} style={{ "--frame-height": `${layout.height}px` } as React.CSSProperties}>
        <div className="map-canvas" style={{ width: canvas.width, height: canvas.height }}>
          <svg
            width={canvas.width}
            height={canvas.height}
            role="group"
            aria-label={`Map of ${count(near.size, "linked topic")} and ${count(shown.length, "link")} between them.${fixed ? "" : " The Matrix view has the same data as a table."}`}
            onPointerDown={z.onPointerDown}
            onClick={(ev) => ev.target === ev.currentTarget && !z.wasDrag() && onSelect(null)}
          >
            {shown.map((e) => {
              const [a, b] = [place(e.a), place(e.b)];
              const on = selected === e;
              const line = { x1: a.x, y1: a.y, x2: b.x, y2: b.y };
              const show = () => setInfo({ text: edgeText(e, label, weight === "normalized") });
              const width = lineWidth(e, weight, max);
              return (
                <g
                  key={edgeId(e)}
                  data-edge={edgeId(e)}
                  className={`map-edge${on ? " selected" : ""}${e.pairs > 1 ? " strong" : ""}${hovered && e.a !== hovered && e.b !== hovered ? " faded" : ""}`}
                  role="button"
                  tabIndex={0}
                  aria-pressed={on}
                  aria-label={edgeText(e, label, weight === "normalized")}
                  onClick={() => onSelect(e)}
                  onKeyDown={(ev: KeyboardEvent) => {
                    if (ev.key !== "Enter" && ev.key !== " ") return;
                    ev.preventDefault();
                    onSelect(e);
                  }}
                  onMouseEnter={show}
                  onMouseLeave={leave}
                  onFocus={show}
                  onBlur={leave}
                  style={{ "--w": `${width}px` } as React.CSSProperties}
                >
                  <line className="map-hit" {...line} strokeWidth={Math.max(12, width)} />
                  <line className="map-line" {...line} />
                </g>
              );
            })}
            {map.topics.filter((t) => (focus ? t.key === focus || near.has(t.key) : layout.at.has(t.key))).map((t) => {
              const at = place(t.key);
              const r = size(t.key);
              const split = subtopics && t.subtopics.length > 0;
              const about = aboutTopic(t);
              const show = () => {
                setInfo(about);
                setHovered(t.key);
              };
              const state = t.key === focus ? " focus" : !near.has(t.key) ? " unlinked" : hovered && !beside.has(t.key) ? " faded" : "";
              const grab = places.grab(t.key, radius(t.size));
              const act = (open: boolean) => (open ? navigate(topicUrl(t.key)) : t.key !== focus && onFocus(t.key));
              return (
                <g
                  key={t.key}
                  data-topic={t.key}
                  className={`map-topic${state}${places.dragging === t.key ? " dragging" : ""}`}
                  role="button"
                  tabIndex={0}
                  aria-pressed={t.key === focus}
                  aria-label={topicName(t)}
                  onPointerDown={grab.onPointerDown}
                  onClick={(ev) => !places.wasDrag() && act(ev.shiftKey)}
                  onKeyDown={(ev) => {
                    grab.onKeyDown(ev);
                    if (ev.key !== "Enter" && ev.key !== " ") return;
                    ev.preventDefault();
                    act(ev.shiftKey);
                  }}
                  onMouseEnter={show}
                  onMouseLeave={leave}
                  onFocus={show}
                  onBlur={leave}
                >
                  <g transform={`translate(${at.x},${at.y})`}>
                    <circle className="map-node" r={r} />
                    <Ring t={t} r={r} />
                    {split ? (
                      <Subtopics t={t} r={r} top={top.get(t.key)} onInfo={(s) => setInfo(s ?? about)} />
                    ) : (
                      <text className="map-count" dy="0.35em">
                        {t.size}
                      </text>
                    )}
                    <text className="map-label" y={r + 16}>
                      {t.label}
                      {split ? <tspan className="map-label-count"> {t.size}</tspan> : null}
                    </text>
                  </g>
                </g>
              );
            })}
            {shown.filter((e) => focus || e === selected).map((e) => {
              const m = mid(e);
              const text = e === selected ? count(e.pairs, "pair") : weightOf(e);
              const width = text.length * 7 + 16;
              return (
                <g key={edgeId(e)} className={`map-marks${e === selected ? " selected" : ""}`} aria-hidden="true" transform={`translate(${m.x},${m.y})`}>
                  <rect className="map-pill" x={-width / 2} y={-11} width={width} height={22} rx={11} />
                  <text className="map-pill-text" dy="0.35em">
                    {text}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      </div>
      <div className="map-about">
        <div className="map-subtopics" aria-hidden="true">
          {told?.largest?.length ? (
            <>
              Largest subtopics
              {told.largest.map((s) => (
                <span key={s.key}>
                  <span title={s.label}>{s.label}</span> <strong>{s.size}</strong>
                </span>
              ))}
            </>
          ) : null}
        </div>
        {/* Under the map, not over it, so it covers nothing. Screen readers have the same text as the name of each topic and link. */}
        <div className="map-info" aria-hidden="true">
          {told ? <p className="map-info-text">{told.text}</p> : null}
        </div>
      </div>
      <MapLegend about={told} />
    </div>
  );
}

// The colours, with the notes of each type in the topic or subtopic described above it.
function MapLegend({ about }: { about: Info | null }) {
  return (
    <ul className="map-legend" aria-label="Note types">
      {LABELS.map((l) => (
        <li key={l}>
          <span className={`map-swatch round label-${l.toLowerCase()}`} />
          {l}
          <strong className="map-legend-count" aria-hidden="true">
            {about?.by_label ? (about.by_label[l] ?? 0) : null}
          </strong>
        </li>
      ))}
    </ul>
  );
}
