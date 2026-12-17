import { type KeyboardEvent, type PointerEvent, type RefObject, useEffect, useLayoutEffect, useRef } from "react";
import { clampZoom, type Point, type scaled, ZOOM_STEP } from "./topicMapLayout";

export const CLICK = 4; // px a press may move and still be a click

// Zooming and moving around the map in its scrolling box. `zoom` is kept by the caller, so it
// outlives a switch to the matrix; `canvasAt` gives the canvas at a zoom.
export function useZoom(
  box: RefObject<HTMLDivElement | null>,
  canvasAt: (zoom: number) => ReturnType<typeof scaled>,
  zoom: number,
  setZoom: (zoom: number) => void,
) {
  const now = useRef(zoom); // ahead of `zoom` when several wheel events come before a render
  const hold = useRef<{ map: Point; box: Point } | null>(null); // the map's point to keep at a place in the box
  const dragged = useRef(false);

  // Zoom around `at`, a place in the box; its middle when left out.
  const zoomTo = (to: number, at?: Point) => {
    const el = box.current!;
    const next = clampZoom(to);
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
  useEffect(() => {
    const el = box.current!;
    const place = (e: { clientX: number; clientY: number }): Point => {
      const r = el.getBoundingClientRect();
      return { x: e.clientX - r.left, y: e.clientY - r.top };
    };
    // A trackpad pinch comes as a wheel with ctrlKey.
    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return;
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
    el.addEventListener("gesturestart", onGesture);
    el.addEventListener("gesturechange", onGesture);
    return () => {
      el.removeEventListener("wheel", onWheel);
      el.removeEventListener("gesturestart", onGesture);
      el.removeEventListener("gesturechange", onGesture);
    };
  }, []);

  // Dragging empty space with a mouse; a finger scrolls the box by itself.
  const stop = useRef<(() => void) | null>(null);
  useEffect(() => () => stop.current?.(), []);
  const onPointerDown = (e: PointerEvent) => {
    dragged.current = false;
    if (e.target !== e.currentTarget || e.button !== 0 || e.pointerType === "touch") return;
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
