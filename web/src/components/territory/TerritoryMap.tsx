import { type CSSProperties, type KeyboardEvent, type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router";
import { useWidth } from "../useWidth";
import { useZoom } from "../useZoom";
import { ZoomButtons } from "../ZoomButtons";
import type { Point } from "./grow";
import { ARROW, type Box, CAPITAL_END, type Continent, type Dot, DOT_END, layoutTerritory, type Line, type LineLabel, MAP_WIDTH, type Province, type TerritoryData, type Text } from "./territoryLayout";
import { CAPITAL_NAME, freeCorner, zoomedNames } from "./zoomedNames";

export type Area = { continent: string } | { province: string };

const MAX_WIDTH = 1400; // the widest it is drawn before zooming
const MAX_ZOOM = 4;
const CARD = 360; // the card's width, as in styles.css, and about its height
const CARD_HEIGHT = 260;
const clampZoom = (k: number) => (k < 1.01 ? 1 : Math.min(MAX_ZOOM, k));

const HUES = 6; // territory-hue-0 … in styles.css; the first continent takes the first
const SHADES = 3;

const outline = (ring: Point[]) => (ring.length ? `M${ring.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join("L")}Z` : "");
const cls = (...names: (string | false | null | undefined)[]) => names.filter(Boolean).join(" ");

// A straight line's visible parts: from end to end, less the room of its label, which is written
// on it when it is open, and the arrowheads at its ends.
function Labelled({ points: [a, b], label, arrow, open, scale }: { points: Point[]; label: LineLabel; arrow: Line["arrow"]; open: boolean; scale: number }) {
  const length = Math.hypot(b[0] - a[0], b[1] - a[1]);
  const [dx, dy] = [(b[0] - a[0]) / length, (b[1] - a[1]) / length];
  const at = (d: number, side = 0) => `${(a[0] + dx * d - dy * side).toFixed(1)},${(a[1] + dy * d + dx * side).toFixed(1)}`;
  // What is around the line keeps its size when the map is scaled, so the room left for it does too.
  const [start, end, head, gap] = [CAPITAL_END / scale, length - DOT_END / scale, ARROW / scale, (label.w / 2 + 3) / scale];
  const middle = (label.x - a[0]) * dx + (label.y - a[1]) * dy;
  const from = arrow === "from" || arrow === "both";
  const to = arrow === "to" || arrow === "both";
  return (
    <>
      <polyline points={`${at(start + (from ? head : 0))} ${at(open ? middle - gap : middle)}`} />
      <polyline points={`${at(open ? middle + gap : middle)} ${at(end - (to ? head : 0))}`} />
      {from ? <polygon points={`${at(start)} ${at(start + head, 5 / scale)} ${at(start + head, -5 / scale)}`} /> : null}
      {to ? <polygon points={`${at(end)} ${at(end - head, 5 / scale)} ${at(end - head, -5 / scale)}`} /> : null}
    </>
  );
}

// A map of continents divided into provinces, with dots in them and lines between, for topics,
// subtopics, notes and links. It draws the data it is given and
// reports clicks; what is selected is the caller's. A dot's title shows on hover or focus,
// and once zooming in (the wheel, a pinch, the buttons, + and -) has made room for it.
export function TerritoryMap({
  data, label, showMuted = true, selectedArea = null, onSelectArea, aboutArea, selectedLine = null, onSelectLine, linkState,
}: {
  data: TerritoryData; // keep the same object while it is unchanged: a new one is laid out again
  label: string; // what the map shows, for screen readers
  showMuted?: boolean; // false hides the muted continents and provinces; the rest stays in place
  selectedArea?: Area | null; // the rest of the map dims
  onSelectArea?: (area: Area) => void;
  aboutArea?: (area: Area) => ReactNode; // a card shown while its name, or a muted area, is hovered
  selectedLine?: string | null;
  onSelectLine?: (id: string) => void;
  linkState?: unknown; // the router state a dot's link carries
}) {
  const layout = useMemo(() => layoutTerritory(data), [data]);
  const [hovered, setHovered] = useState<string | null>(null);
  const [hoveredLine, setHoveredLine] = useState<string | null>(null);
  const { width, height } = layout;

  // Zooming widens the map inside its box, which scrolls; the box keeps the height it had.
  const [zoom, setZoom] = useState(1);
  const box = useRef<HTMLDivElement>(null);
  const inner = useWidth(box) || MAP_WIDTH;
  const base = Math.max(MAP_WIDTH, Math.min(MAX_WIDTH, inner));
  const canvasAt = (k: number) => {
    const w = base * k;
    const margin = Math.max(0, (inner - w) / 2);
    return {
      from: (p: { x: number; y: number }) => ({ x: (p.x - margin) / w, y: p.y / w }),
      to: (p: { x: number; y: number }) => ({ x: p.x * w + margin, y: p.y * w }),
    };
  };
  const z = useZoom(box, canvasAt, zoom, setZoom, clampZoom, {
    wheel: true,
    drags: (e) => !(e.target as Element).closest("a, button, .territory-hit:not(.is-hover)"),
  });
  const scale = (base * zoom) / width;
  const names = useMemo(() => (zoom > 1 ? zoomedNames(data, layout, scale) : null), [data, layout, scale, zoom]);
  const corner = useMemo(() => freeCorner(data, layout, base / width), [data, layout, base, width]);
  const showsLabel = (l: { id: string; label: LineLabel | null }) => !!l.label && (!l.label.hidden || !!names?.labels.has(l.id) || pointed(l.id));

  // Shapes scale with the map's width; text keeps its size, so places are given in percent.
  const left = (x: number) => `${(x / width) * 100}%`;
  const top = (y: number) => `${(y / height) * 100}%`;
  const centred = (b: Box): CSSProperties => ({ left: left(b.x + b.w / 2), top: top(b.y + b.h / 2), width: b.w + 8 });

  const lit = data.continents.filter((c) => !c.muted);
  const hue = (c: Continent) => `territory-hue-${lit.indexOf(c) % HUES}`;
  const continentOf = new Map(data.continents.map((c) => [c.id, c]));
  const shown = data.continents.flatMap((c, i) => (showMuted || !c.muted ? [{ c, at: layout.continents[i] }] : []));
  const places = new Map(layout.provinces.map((p) => [p.id, p]));
  const provinces = data.provinces.flatMap((p) => (showMuted || !p.muted ? [{ p, at: places.get(p.id)!, shade: data.provinces.filter((o) => o.continent === p.continent).indexOf(p) % SHADES }] : []));

  const selects = (p: Province) => !selectedArea || ("continent" in selectedArea ? selectedArea.continent === p.continent : selectedArea.province === p.id);
  const dimmed = (p: Province) => !p.muted && !selects(p);
  const faded = (c: Continent) => !c.muted && !data.provinces.some((p) => p.continent === c.id && selects(p));
  const lines = new Map(data.lines.map((l) => [l.id, l]));
  const provinceOf = new Map(data.provinces.map((p) => [p.id, p]));
  // A line is pointed at by itself or by its dot; its label shows then even when it is hidden.
  const pointed = (id: string) => {
    const to = lines.get(id)!.to;
    return hoveredLine === id || (hovered !== null && typeof to === "object" && "dot" in to && to.dot === hovered);
  };
  // Its title goes above a dot low in the box, and not past the box's sides.
  const [tipAt, setTipAt] = useState({ above: false, shift: 0 });
  const point = (id: string, el: Element) => {
    const [d, b] = [el.getBoundingClientRect(), box.current!.getBoundingClientRect()];
    const x = d.left + d.width / 2;
    const room = Math.min(128, b.width / 2);
    setTipAt({ above: d.bottom + 60 > b.bottom, shift: Math.max(b.left + room, Math.min(b.right - room, x)) - x });
    setHovered(id);
  };
  const tip = hovered === null || names?.dots.get(hovered)?.cut === false ? null : { dot: data.dots.find((d) => d.id === hovered), at: layout.dots.find((d) => d.id === hovered) };

  // The card about an area hangs from its name, outside the scrolled box, which would cut it.
  const frame = useRef<HTMLDivElement>(null);
  const nameOf = useRef(new Map<string, HTMLElement>());
  const [card, setCard] = useState<{ area: Area; left: number; top?: number; bottom?: number } | null>(null);
  const tell = (area: Area) => {
    const el = nameOf.current.get("continent" in area ? area.continent : area.province);
    if (!aboutArea || !el || !frame.current) return;
    const [n, f] = [el.getBoundingClientRect(), frame.current.getBoundingClientRect()];
    const room = Math.min(CARD / 2 + 8, f.width / 2);
    const below = n.bottom + CARD_HEIGHT < window.innerHeight || n.top < CARD_HEIGHT;
    setCard({
      area,
      left: Math.max(room, Math.min(f.width - room, n.left + n.width / 2 - f.left)),
      ...(below ? { top: n.bottom - f.top + 6 } : { bottom: f.bottom - n.top + 6 }),
    });
  };
  const untell = () => setCard(null);
  useEffect(untell, [zoom, data, showMuted]);
  const telling = (area: Area) => ({
    ref: (el: HTMLElement | null) => {
      const id = "continent" in area ? area.continent : area.province;
      if (el) nameOf.current.set(id, el);
      else nameOf.current.delete(id);
    },
    onMouseEnter: () => tell(area),
    onMouseLeave: untell,
    onFocus: () => tell(area),
    onBlur: untell,
  });
  const mutedArea = (p: Province): Area => (continentOf.get(p.continent)!.muted ? { continent: p.continent } : { province: p.id });

  const words = (t: Text, count?: number) =>
    t.lines.map((l, i) => (
      <span key={i} className="territory-line">
        {l}
        {i === t.lines.length - 1 && count !== undefined ? <span className="territory-count"> {count}</span> : null}
      </span>
    ));
  const notes = ({ count: n, unit = "note" }: Continent | Province) => (n === undefined ? "" : `, ${n} ${unit}${n === 1 ? "" : "s"}`);

  return (
    <div className="territory-frame" ref={frame} onKeyDown={z.onKeyDown}>
      <div className={`map-controls at-${corner.replace(" ", "-")}`}>
        <ZoomButtons zoom={zoom} min={1} max={MAX_ZOOM} z={z} />
      </div>
      <div
        className={cls("territory-scroll", zoom > 1 && "is-zoomed")}
        ref={box}
        style={zoom > 1 ? { height: (base * height) / width } : undefined}
        onPointerDown={z.onPointerDown}
        onScroll={untell}
      >
      <div
        className="territory"
        role="group"
        aria-label={label}
        style={{ aspectRatio: `${width} / ${height}`, width: base * zoom }}
        onKeyDown={(e: KeyboardEvent) => {
          if (e.key !== "Escape") return;
          setHovered(null);
          untell();
        }}
      >
        <svg viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
          {shown.map(({ c, at }) => <path key={c.id} className="territory-shelf" d={outline(showMuted ? at.coast : at.litCoast)} />)}
          {provinces.map(({ p, at, shade }) => (
            <path
              key={p.id}
              d={outline(at.border)}
              className={cls("territory-province", p.muted ? "is-muted" : `${hue(continentOf.get(p.continent)!)} territory-shade-${shade}`, dimmed(p) && "is-dim")}
              onMouseEnter={p.muted ? () => tell(mutedArea(p)) : undefined}
              onMouseLeave={p.muted ? untell : undefined}
            >
              {p.hint && !aboutArea ? <title>{p.hint}</title> : null}
            </path>
          ))}
          {shown.map(({ c, at }) => (
            <path key={c.id} d={outline(showMuted ? at.coast : at.litCoast)} className={cls("territory-coast", c.muted ? "is-muted" : hue(c), faded(c) && "is-dim")}>
              {c.hint && !aboutArea ? <title>{c.hint}</title> : null}
            </path>
          ))}
          {layout.lines.map((at) => {
            const line = lines.get(at.id)!;
            const points = at.points.map((p) => p.map((n) => n.toFixed(1)).join()).join(" ");
            const picks = line.marker !== undefined && onSelectLine;
            return (
              <g key={at.id} className={cls("territory-link", `is-${line.kind}`, selectedLine === at.id && "is-selected", at.label && pointed(at.id) && "is-pointed")}>
                {at.label ? <Labelled points={at.points} label={at.label} arrow={line.arrow} open={showsLabel(at)} scale={scale} /> : <polyline points={points} />}
                {at.label ? <polyline className="territory-hit is-hover" points={points} onMouseEnter={() => setHoveredLine(at.id)} onMouseLeave={() => setHoveredLine(null)} /> : null}
                {picks ? <polyline className="territory-hit" points={points} onClick={() => onSelectLine(at.id)} /> : null}
              </g>
            );
          })}
        </svg>

        {shown.map(({ c, at }) =>
          c.muted ? (
            <span key={c.id} className="territory-name is-muted" style={centred(at.name.box)} title={aboutArea ? undefined : c.hint ? `${c.hint}: ${c.name}` : c.name} tabIndex={aboutArea ? 0 : undefined} {...telling({ continent: c.id })}>{words(at.name)}</span>
          ) : (
            <button
              key={c.id}
              type="button"
              className={cls("territory-name is-continent", hue(c), faded(c) && "is-dim")}
              style={{ ...centred(at.name.box), top: top(at.name.box.y + at.name.box.h) }}
              title={aboutArea ? undefined : c.name}
              {...telling({ continent: c.id })}
              aria-pressed={!!selectedArea && "continent" in selectedArea && selectedArea.continent === c.id}
              aria-label={`Topic ${c.name}${notes(c)}`}
              onClick={() => onSelectArea?.({ continent: c.id })}
            >
              {words(at.name, c.count)}
            </button>
          ),
        )}
        {provinces.map(({ p, at }) =>
          !at.name ? null : p.muted ? (
            <span key={p.id} className="territory-name is-muted" style={centred(at.name.box)} title={aboutArea ? undefined : p.hint ? `${p.hint}: ${p.name}` : (p.name ?? "")} tabIndex={aboutArea ? 0 : undefined} {...telling({ province: p.id })}>{words(at.name)}</span>
          ) : (
            <button
              key={p.id}
              type="button"
              className={cls("territory-name is-province", dimmed(p) && "is-dim")}
              style={centred(at.name.box)}
              title={aboutArea ? undefined : (p.name ?? "")}
              {...telling({ province: p.id })}
              aria-pressed={!!selectedArea && "province" in selectedArea && selectedArea.province === p.id}
              aria-label={`Subtopic ${p.name}${notes(p)}`}
              onClick={() => onSelectArea?.({ province: p.id })}
            >
              {words(at.name, p.count)}
            </button>
          ),
        )}
        {layout.lines.map((at) => (at.label && showsLabel(at) ? (
          <span
            key={at.id}
            className={cls("territory-name is-relation", pointed(at.id) && "is-pointed")}
            style={{ left: left(at.label.x), top: top(at.label.y), transform: `translate(-50%, -50%) rotate(${at.label.angle.toFixed(1)}deg)` }}
          >
            {at.label.text}
          </span>
        ) : null))}
        {data.dots.map((d: Dot, i) => (
          <Link
            key={d.id}
            to={d.href}
            state={linkState}
            aria-label={d.title}
            className={cls("territory-dot", d.label && `label-${d.label.toLowerCase()}`, dimmed(provinceOf.get(d.province)!) && "is-dim")}
            style={{ left: left(layout.dots[i].x), top: top(layout.dots[i].y) }}
            onMouseEnter={(e) => point(d.id, e.currentTarget)}
            onMouseLeave={() => setHovered(null)}
            onFocus={(e) => point(d.id, e.currentTarget)}
            onBlur={() => setHovered(null)}
            draggable={false}
          >
            {names?.dots.has(d.id) ? <span className={`territory-dot-name is-${names.dots.get(d.id)!.side}`} style={{ width: names.dots.get(d.id)!.width }}>{d.title}</span> : null}
          </Link>
        ))}
        {layout.capital ? (
          <>
            <span className="territory-capital" aria-hidden="true" style={{ left: left(layout.capital.x), top: top(layout.capital.y) }} />
            <span className="territory-name is-capital" style={{ left: left(layout.capital.x), top: `calc(${top(layout.capital.y)} + ${CAPITAL_NAME}px)` }}>{words(layout.capital.text)}</span>
          </>
        ) : null}
        {layout.lines.map((at) => {
          const line = lines.get(at.id)!;
          return at.marker ? (
            <button
              key={at.id}
              type="button"
              className="territory-marker"
              data-line={at.id}
              style={{ left: left(at.marker[0]), top: top(at.marker[1]) }}
              aria-pressed={selectedLine === at.id}
              aria-label={line.name}
              title={line.name}
              onClick={() => onSelectLine?.(at.id)}
            >
              {line.marker}
            </button>
          ) : null;
        })}
        {tip?.dot && tip.at ? (
          <span
            className={cls("territory-tip", tipAt.above && "is-above")}
            aria-hidden="true"
            style={{ left: `calc(${left(tip.at.x)} + ${tipAt.shift}px)`, top: top(tip.at.y) }}
          >
            {tip.dot.title}
          </span>
        ) : null}
      </div>
      </div>
      {card && aboutArea ? (
        <div className="territory-card" role="tooltip" style={{ left: card.left, top: card.top, bottom: card.bottom }}>
          {aboutArea(card.area)}
        </div>
      ) : null}
    </div>
  );
}
