import { type KeyboardEvent, type PointerEvent, type RefObject, useEffect, useLayoutEffect, useRef } from "react";

const ZOOM_STEP = 1.25;
const GESTURE = 200; // ms without a wheel event that end a scroll

export interface Point {
  x: number;
  y: number;
}

// A map's canvas at one zoom: from a place in the scrolled box to the map's own point, and back.
export interface Canvas {
  from: (p: Point) => Point;
  to: (p: Point) => Point;
}

export const CLICK = 4; // px a press may move and still be a click

// Zooming and moving around the map in its scrolling box. `zoom` is kept by the caller, so it
// can outlive the map; `canvasAt` gives the canvas at a zoom, and `clamp` keeps a zoom in range.
// With `wheel`, a plain scroll over the map zooms too, except one that began outside it or that
// zooms out as far as it goes: those move the page. A drag moves the map from `drags`' targets.
export function useZoom(
  box: RefObject<HTMLDivElement | null>,
  canvasAt: (zoom: number) => Canvas,
  zoom: number,
  setZoom: (zoom: number) => void,
  clamp: (zoom: number) => number,
  { wheel = false, drags = (e: PointerEvent) => e.target === e.currentTarget } = {},
) {
  const now = useRef(zoom); // ahead of `zoom` when several wheel events come before a render
  const hold = useRef<{ map: Point; box: Point } | null>(null); // the map's point to keep at a place in the box
  const dragged = useRef(false);

  // Zoom around `at`, a place in the box; its middle when left out.
  const zoomTo = (to: number, at?: Point) => {
    const el = box.current!;
    const next = clamp(to);
    if (next === now.current) return;
    const place = at ?? { x: el.clientWidth / 2, y: el.clientHeight / 2 };
    if (!hold.current) {
      hold.current = { map: canvasAt(now.current).from({ x: el.scrollLeft + place.x, y: el.scrollTop + place.y }), box: place };
    }
    now.current = next;
    setZoom(next);
  };

  useLayoutEffect(() => {
    now.current = zoom;
    const el = box.current;
    if (!hold.current || !el) return;
    const p = canvasAt(zoom).to(hold.current.map);
    el.scrollLeft = p.x - hold.current.box.x;
    el.scrollTop = p.y - hold.current.box.y;
    hold.current = null;
  }, [zoom]);

  // Listeners React can't add: it makes wheel passive, so the page would zoom too.
  const zoomer = useRef(zoomTo);
  zoomer.current = zoomTo;
  const clamper = useRef(clamp);
  clamper.current = clamp;
  useEffect(() => {
    const el = box.current!;
    const place = (e: { clientX: number; clientY: number }): Point => {
      const r = el.getBoundingClientRect();
      return { x: e.clientX - r.left, y: e.clientY - r.top };
    };
    // A trackpad pinch comes as a wheel with ctrlKey.
    // What the scroll going on does: it keeps to it, so a map passing under the pointer, or the end
    // of the zoom, doesn't turn one into the other.
    let scroll: { zooms: boolean; at: number } | null = null;
    const plain = (e: WheelEvent) => {
      const same = scroll && e.timeStamp - scroll.at < GESTURE;
      const inside = el.contains(e.target as Node);
      const zooms = same ? scroll!.zooms : inside && clamper.current(now.current * Math.exp(-e.deltaY)) !== now.current;
      scroll = { zooms, at: e.timeStamp };
      return inside && zooms;
    };
    const onPage = (e: WheelEvent) => {
      if (!el.contains(e.target as Node)) plain(e);
    };
    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) {
        if (!wheel || Math.abs(e.deltaX) > Math.abs(e.deltaY) || !plain(e)) return;
        e.preventDefault();
        const delta = Math.max(-100, Math.min(100, e.deltaMode ? e.deltaY * 33 : e.deltaY));
        zoomer.current(now.current * Math.exp(-delta * 0.0025), place(e));
        return;
      }
      e.preventDefault();
      const delta = Math.max(-25, Math.min(25, e.deltaMode ? e.deltaY * 16 : e.deltaY));
      zoomer.current(now.current * Math.exp(-delta * 0.01), place(e));
    };
    // Safari has its own events for a pinch.
    type Gesture = Event & { scale: number; clientX: number; clientY: number };
    let start = 1;
    const onGesture = (event: Event) => {
      const e = event as Gesture;
      e.preventDefault();
      if (e.type === "gesturestart") start = now.current;
      else zoomer.current(start * e.scale, place(e));
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    if (wheel) window.addEventListener("wheel", onPage, { passive: true });
    el.addEventListener("gesturestart", onGesture);
    el.addEventListener("gesturechange", onGesture);
    return () => {
      el.removeEventListener("wheel", onWheel);
      window.removeEventListener("wheel", onPage);
      el.removeEventListener("gesturestart", onGesture);
      el.removeEventListener("gesturechange", onGesture);
    };
  }, [wheel]);

  // Dragging empty space with a mouse; a finger scrolls the box by itself.
  const stop = useRef<(() => void) | null>(null);
  useEffect(() => () => stop.current?.(), []);
  const onPointerDown = (e: PointerEvent) => {
    dragged.current = false;
    if (!drags(e) || e.button !== 0 || e.pointerType === "touch") return;
    const el = box.current!;
    const from = { x: e.clientX, y: e.clientY, left: el.scrollLeft, top: el.scrollTop };
    const move = (m: globalThis.PointerEvent) => {
      const [dx, dy] = [m.clientX - from.x, m.clientY - from.y];
      if (Math.hypot(dx, dy) >= CLICK) dragged.current = true;
      if (!dragged.current) return;
      el.scrollLeft = from.left - dx;
      el.scrollTop = from.top - dy;
    };
    const end = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", end);
      window.removeEventListener("pointercancel", end);
      stop.current = null;
    };
    stop.current?.();
    stop.current = end;
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", end);
    window.addEventListener("pointercancel", end);
  };

  const zoomIn = () => zoomTo(now.current * ZOOM_STEP);
  const zoomOut = () => zoomTo(now.current / ZOOM_STEP);
  const reset = () => zoomTo(1);
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.metaKey || e.ctrlKey || e.altKey) return; // the browser's own zoom
    const act = { "+": zoomIn, "=": zoomIn, "-": zoomOut, "0": reset }[e.key];
    if (!act) return;
    e.preventDefault();
    act();
  };
  // Whether the click that just ended was a drag.
  return { onPointerDown, onKeyDown, wasDrag: () => dragged.current, zoomIn, zoomOut, reset };
}
