import { type KeyboardEvent, type PointerEvent, useEffect, useRef, useState } from "react";

export const PANEL_WIDTH = 520;
const MIN_PANEL = 320;
const MIN_MAP = 420;
const LINE = 16; // its own width, as in styles.css
const STEP = 20;
const KEY = "topic-map-panel-width";

// The panel's width, remembered by this browser.
export function usePanelWidth(): [number, (width: number) => void] {
  const [width, setWidth] = useState(() => {
    try {
      return Number(localStorage.getItem(KEY)) || PANEL_WIDTH;
    } catch {
      return PANEL_WIDTH; // storage is off
    }
  });
  const change = (w: number) => {
    setWidth(w);
    try {
      localStorage.setItem(KEY, String(w));
    } catch {
      // only not remembered
    }
  };
  return [width, change];
}

// The line between the map and the panel: drag it, or move it with the arrow keys; a double click
// goes back to the default width.
export function Splitter({ width, onChange }: { width: number; onChange: (width: number) => void }) {
  const line = useRef<HTMLDivElement>(null);
  const stop = useRef<(() => void) | null>(null);
  useEffect(() => () => stop.current?.(), []);

  const clamp = (w: number) => {
    const row = line.current?.parentElement?.clientWidth || Infinity;
    return Math.round(Math.max(MIN_PANEL, Math.min(row - MIN_MAP - LINE, w)));
  };
  const onPointerDown = (e: PointerEvent) => {
    if (e.button !== 0) return;
    e.preventDefault(); // no text selection
    line.current?.focus({ preventScroll: true });
    const [from, start] = [e.clientX, clamp(width)];
    const move = (m: globalThis.PointerEvent) => onChange(clamp(start + from - m.clientX));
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
  const onKeyDown = (e: KeyboardEvent) => {
    const by = { ArrowLeft: STEP, ArrowRight: -STEP }[e.key];
    if (!by) return;
    e.preventDefault();
    onChange(clamp(clamp(width) + by));
  };
  return (
    <div
      ref={line}
      className="map-splitter"
      role="separator"
      aria-orientation="vertical"
      aria-label="Width of the topic edge panel"
      aria-valuenow={width}
      aria-valuemin={MIN_PANEL}
      tabIndex={0}
      title="Drag to resize, double-click to reset"
      onPointerDown={onPointerDown}
      onKeyDown={onKeyDown}
      onDoubleClick={() => onChange(PANEL_WIDTH)}
    />
  );
}
