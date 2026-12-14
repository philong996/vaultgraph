// The Hierarchy's URLs: the tree index at /understand/hierarchy, one note in focus at
// /understand/hierarchy/focus?note=… with the tree (`root`) and the levels shown (`up`, `down`).

export const INDEX_PATH = "/understand/hierarchy";
export const FOCUS_PATH = "/understand/hierarchy/focus";

export type Up = "1" | "all";
export type Down = "1" | "2" | "all";

export interface FocusView {
  root?: string | null;
  up?: Up;
  down?: Down;
}

// Defaults are left out of the URL.
export function focusUrl(note: string, view: FocusView = {}): string {
  const q = new URLSearchParams({ note });
  if (view.root) q.set("root", view.root);
  if (view.up && view.up !== "all") q.set("up", view.up);
  if (view.down && view.down !== "2") q.set("down", view.down);
  return `${FOCUS_PATH}?${q}`;
}

export function readUp(v: string | null): Up {
  return v === "1" ? "1" : "all";
}

export function readDown(v: string | null): Down {
  return v === "1" || v === "all" ? v : "2";
}

// Levels below the note for the API: null for every level.
export function downLevels(d: Down): number | null {
  return d === "all" ? null : Number(d);
}
