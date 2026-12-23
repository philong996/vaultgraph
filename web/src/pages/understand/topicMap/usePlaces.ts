import { type KeyboardEvent, type PointerEvent, useEffect, useRef, useState } from "react";
import { type Layout, type Point, putInside, type Size } from "./topicMapLayout";
import { CLICK } from "../../../components/useZoom";

interface Places {
  at: ReadonlyMap<string, Point>; // by topic key, on the unzoomed map
  area: Size; // what holds them all, the layout included
}

const NONE: Places = { at: new Map(), area: { width: 0, height: 0 } };
const NUDGE = 20;
const ARROWS: Record<string, Point> = {
  ArrowLeft: { x: -NUDGE, y: 0 }, ArrowRight: { x: NUDGE, y: 0 }, ArrowUp: { x: 0, y: -NUDGE }, ArrowDown: { x: 0, y: NUDGE },
};

// Kept until the page reloads, so opening a topic and coming back finds the circles where they were put.
// Each map has its own: the one of every topic, and the one on each topic's page.
const kept = new Map<string, Places>();

export function forgetPlaces() {
  kept.clear();
}

// Where the user put topics by hand, over the layout: by dragging a circle, or Shift and the arrow keys.
export function usePlaces(name: string, layout: Layout, zoom: number, frame: Size) {
  const latest = () => kept.get(name) ?? NONE;
  const [moved, setMoved] = useState(latest);
  const [dragging, setDragging] = useState<string | null>(null);
  const dragged = useRef(false);
  const stop = useRef<(() => void) | null>(null);
  useEffect(() => () => stop.current?.(), []);

  const change = (places: Places) => {
    kept.set(name, places);
    setMoved(places);
  };
  const areaOf = (p: Places): Size => ({ width: Math.max(layout.width, p.area.width), height: Math.max(layout.height, p.area.height) });
  const put = (key: string, r: number, p: Point) => {
    const next = putInside(layout, zoom, areaOf(latest()), frame, p, r);
    change({ at: new Map(latest().at).set(key, next.at), area: next.area });
  };
  const at = (key: string): Point => moved.at.get(key) ?? layout.at.get(key)!;

  const grab = (key: string, r: number) => ({
    onPointerDown: (e: PointerEvent) => {
      dragged.current = false;
      if (e.button !== 0 || e.pointerType === "touch" || e.metaKey || e.ctrlKey) return; // a finger scrolls the map
      const [from, start] = [{ x: e.clientX, y: e.clientY }, at(key)];
      const move = (m: globalThis.PointerEvent) => {
        const [dx, dy] = [m.clientX - from.x, m.clientY - from.y];
        if (!dragged.current && Math.hypot(dx, dy) < CLICK) return;
        dragged.current = true;
        setDragging(key);
        put(key, r, { x: start.x + dx / zoom, y: start.y + dy / zoom });
      };
      const end = () => {
        window.removeEventListener("pointermove", move);
        window.removeEventListener("pointerup", end);
        window.removeEventListener("pointercancel", end);
        stop.current = null;
        setDragging(null);
      };
      stop.current?.();
      stop.current = end;
      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", end);
      window.addEventListener("pointercancel", end);
    },
    onKeyDown: (e: KeyboardEvent) => {
      const by = e.shiftKey ? ARROWS[e.key] : undefined;
      if (!by) return;
      e.preventDefault();
      put(key, r, { x: at(key).x + by.x, y: at(key).y + by.y });
    },
  });
  const wasDrag = () => dragged.current; // whether the click that just ended was a drag

  const anyMoved = [...moved.at.keys()].some((k) => layout.at.has(k));
  return { at, area: areaOf(moved), grab, wasDrag, dragging, anyMoved, reset: () => change(NONE) };
}
