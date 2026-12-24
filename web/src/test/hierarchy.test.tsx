import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { S } from "../api/client";
import { counted, renderApp } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

const evg = (name: string) => `Evergreen/${name}.md`;
const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });

// --- Index -------------------------------------------------------------------------

const tree = (name: string, size: number, depth: number, changed: string): S["TreeRow"] => ({ root: evg(name), size, depth, changed });

const trees: S["TreeRow"][] = [
  tree("Critical Thinking", 10, 2, "2026-01-01T00:00:00Z"),
  tree("Data Engineering Lifecycle", 8, 3, "2026-12-01T00:00:00Z"),
  ...Array.from({ length: 10 }, (_, i) => tree(`Tree ${String(i).padStart(2, "0")}`, 2, 1, "2026-02-01T00:00:00Z")),
];

const index = (cycles: string[][] = []): S["HierarchyIndex"] => ({ relations: ["belong-to", "instance-of", "contribute-to"], cycles, trees });

const rowNames = () => screen.getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("link")[0].textContent);

describe("Hierarchy index", () => {
  it("is what the Hierarchy tab opens: the trees, largest first, never expanded", async () => {
    renderApp("/understand/hierarchy", { "/knowledge/hierarchy": index() });
    expect(await screen.findByText(counted(/12 trees of belong-to, instance-of and contribute-to relations/))).toBeInTheDocument();
    expect(screen.getByRole("status", { name: "Cycles" })).toHaveTextContent("0 cycles · every tree has a clear root");
    expect(rowNames()).toHaveLength(12);
    expect(rowNames().slice(0, 2)).toEqual(["Critical Thinking", "Data Engineering Lifecycle"]);
    expect(screen.queryByRole("combobox", { name: "Sort" })).not.toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Pages" })).not.toBeInTheDocument();
    const first = screen.getAllByRole("row")[1];
    expect(screen.getAllByRole("columnheader").map((h) => h.textContent)).toEqual(["Root note", "Notes below", "Depth", "Changed", "Focus"]);
    expect(within(first).getByRole("link", { name: "Focus on Critical Thinking" })).toHaveAttribute(
      "href", "/understand/hierarchy/focus?note=Evergreen%2FCritical+Thinking.md",
    );
  });

  it("sorts by a click on a column header, keeping the sort in the URL", async () => {
    renderApp("/understand/hierarchy", { "/knowledge/hierarchy": index() });
    await screen.findByRole("table");
    await userEvent.click(screen.getByRole("button", { name: "Depth" }));
    expect(rowNames()[0]).toBe("Data Engineering Lifecycle");
    expect(screen.getByTestId("where")).toHaveTextContent("/understand/hierarchy?sort=depth&dir=desc");
    await userEvent.click(screen.getByRole("button", { name: "Changed" }));
    expect(rowNames().slice(0, 2)).toEqual(["Data Engineering Lifecycle", "Tree 00"]);
    await userEvent.click(screen.getByRole("button", { name: "Root note" }));
    expect(rowNames().slice(0, 3)).toEqual(["Critical Thinking", "Data Engineering Lifecycle", "Tree 00"]);
    await userEvent.click(screen.getByRole("button", { name: "Notes below" }));
    expect(rowNames()[0]).toBe("Critical Thinking");
    const focus = screen.getByRole("columnheader", { name: "Focus" });
    expect(within(focus).queryByRole("button")).not.toBeInTheDocument();
  });

  it("shows 50 trees a page", async () => {
    const many = Array.from({ length: 55 }, (_, i) => tree(`Many ${String(i).padStart(2, "0")}`, 60 - i, 1, "2026-02-01T00:00:00Z"));
    renderApp("/understand/hierarchy", { "/knowledge/hierarchy": { ...index(), trees: many } });
    await screen.findByRole("table");
    expect(rowNames()).toHaveLength(50);
    await userEvent.click(within(screen.getByRole("navigation", { name: "Pages" })).getByRole("button", { name: "Page 2" }));
    expect(rowNames()).toEqual(["Many 50", "Many 51", "Many 52", "Many 53", "Many 54"]);
  });

  it("warns about cycles and links each of their notes to its focus page", async () => {
    renderApp("/understand/hierarchy", { "/knowledge/hierarchy": index([[evg("Cyc A"), evg("Cyc B")]]) });
    const status = await screen.findByRole("status", { name: "Cycles" });
    expect(status).toHaveClass("warn");
    expect(status).toHaveTextContent("1 cycle");
    expect(within(status).getAllByRole("link").map((a) => a.textContent)).toEqual(["Cyc A", "Cyc B", "Cyc A"]);
    expect(within(status).getAllByRole("link")[1]).toHaveAttribute("href", "/understand/hierarchy/focus?note=Evergreen%2FCyc+B.md");
  });
});

// --- Search ------------------------------------------------------------------------

const hit = (title: string, more: Partial<S["HierarchyHit"]>): S["HierarchyHit"] => ({
  path: evg(title), title, label: "Evergreen", subtype: "concept", trees: 0, is_root: false, size: 0, root: null, level: null, ...more,
});

const hits = [
  hit("Data Engineering Lifecycle", { is_root: true, trees: 1, size: 8, root: evg("Data Engineering Lifecycle"), level: 0 }),
  hit("Data Ingestion", { trees: 1, root: evg("Data Engineering Lifecycle"), level: 1 }),
  hit("Database", {}),
  ...Array.from({ length: 5 }, (_, i) => hit(`Data ${i}`, {})),
];

describe("Hierarchy search", () => {
  it("lists notes with the match in bold, their place and a tag, and opens the picked one in focus", async () => {
    const { fetchMock } = renderApp("/understand/hierarchy", {
      "/knowledge/hierarchy": index(),
      "/knowledge/hierarchy/search": (url: URL) => json(url.searchParams.get("limit") === "50" ? [...hits, hit("Data more", {})] : hits),
    });
    const box = await screen.findByRole("combobox", { name: "Find a note to focus on…" });
    await userEvent.keyboard("/");
    expect(box).toHaveFocus();
    await userEvent.type(box, "data");
    const list = await screen.findByRole("listbox", { name: "Matching notes" });
    const options = within(list).getAllByRole("option");
    expect(options).toHaveLength(8);
    expect(options[0]).toHaveTextContent("Data Engineering Lifecycle8 notes belowroot");
    expect(within(options[0]).getByText("Data", { selector: "strong" })).toBeInTheDocument();
    expect(options[1]).toHaveTextContent("Data Engineering Lifecycle · L1in 1 tree");
    expect(options[2]).toHaveTextContent("no tree");
    await userEvent.click(screen.getByRole("button", { name: "Show all matches" }));
    await waitFor(() => expect(within(screen.getByRole("listbox")).getAllByRole("option")).toHaveLength(9));
    expect(fetchMock.mock.calls.some(([u]) => String(u).includes("limit=50"))).toBe(true);
    await userEvent.keyboard("{ArrowDown}{Enter}");
    expect(screen.getByTestId("where")).toHaveTextContent("/understand/hierarchy/focus?note=Evergreen%2FData+Ingestion.md");
  });
});

// --- Focus -------------------------------------------------------------------------

const below: Record<string, S["Below"][]> = {
  "1": [{ path: evg("Child"), relation: "belong-to", level: 1, size: 2, truncated: true, children: [] }],
  "2": [{
    path: evg("Child"), relation: "belong-to", level: 1, size: 2, truncated: false,
    children: [{ path: evg("Grand"), relation: "instance-of", level: 2, size: 1, truncated: true, children: [] }],
  }],
};

const bigPath: S["TreePath"] = {
  root: evg("Big"), level: 2, tree_size: 6, tree_depth: 3,
  ancestors: [
    { path: evg("Big"), level: 0, relation: null, siblings: [] },
    { path: evg("Mid"), level: 1, relation: "belong-to", siblings: [{ path: evg("Mid two"), relation: "belong-to" }] },
  ],
  note_relation: "instance-of",
  siblings: [{ path: evg("Sib"), relation: "contribute-to" }],
};

const smallPath: S["TreePath"] = {
  root: evg("Small"), level: 1, tree_size: 1, tree_depth: 1,
  ancestors: [{ path: evg("Small"), level: 0, relation: null, siblings: [] }], note_relation: "belong-to", siblings: [],
};

const focusOf = (url: URL) => {
  const path = url.searchParams.get("path")!;
  const down = url.searchParams.get("down") ?? "all";
  if (path === evg("Grand")) {
    return json({ path, paths: [], selected: null, size: 1, relations_below: {}, cycles: [],
                  below: [{ path: evg("Deep"), relation: "belong-to", level: 1, size: 0, truncated: false, children: [] }] });
  }
  if (path === evg("Alone")) {
    return json({ path, paths: [], selected: null, size: 0, relations_below: {}, below: [], cycles: [] });
  }
  const f: S["HierarchyFocus"] = {
    path, paths: [bigPath, smallPath], selected: url.searchParams.get("root") === evg("Small") ? 1 : 0,
    size: 3, relations_below: { "belong-to": 2, "instance-of": 1 }, below: below[down] ?? below["2"], cycles: [],
  };
  return json(f);
};

const openX = async (query = "") => {
  const r = renderApp(`/understand/hierarchy/focus?note=${encodeURIComponent(evg("X"))}${query}`, { "/knowledge/hierarchy/focus": focusOf });
  await screen.findByRole("heading", { level: 1, name: "X" });
  return r;
};

const outlineRows = () =>
  within(screen.getByRole("region", { name: "Tree around this note" })).getAllByRole("listitem").map((li) =>
    [li.querySelector(".outline-level")!.textContent, li.querySelector(".outline-note a, .outline-note strong")!.textContent]);

describe("Hierarchy focus", () => {
  it("shows the breadcrumb, the ancestors, the note highlighted, and the notes below", async () => {
    await openX();
    const title = within(screen.getByRole("heading", { level: 1 })).getByRole("link", { name: "X" });
    expect(title).toHaveAttribute("href", "/note?path=Evergreen%2FX.md");
    const crumbs = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(within(crumbs).getAllByRole("link").map((a) => a.textContent)).toEqual(["Big", "Mid"]);
    expect(outlineRows()).toEqual([["L0", "Big"], ["L1", "Mid"], ["L2", "X"], ["L3", "Child"], ["L4", "Grand"]]);
    const focused = screen.getByText("X", { selector: "strong" }).closest("li")!;
    expect(focused).toHaveClass("outline-focus");
    expect(focused).toHaveTextContent("3 notes below");
    expect(within(focused).getByText("instance-of")).toHaveClass("rel-instance-of");
    expect(screen.getByText("root · 6 notes")).toBeInTheDocument();
    const side = screen.getByRole("complementary", { name: "About this note" });
    expect(side).toHaveTextContent("Mid · instance-of");
    expect(side).toHaveTextContent("belong-to 2instance-of 1");
  });

  it("lists the trees as cards in the side panel; a click shows that tree and keeps its root in the URL", async () => {
    const { fetchMock } = await openX();
    expect(screen.queryByRole("combobox", { name: "Tree to show" })).not.toBeInTheDocument();
    const cards = screen.getByRole("list", { name: "In 2 trees" });
    const [big, small] = within(cards).getAllByRole("button");
    expect(big).toHaveTextContent("Bigvia MidLevel 2 of 3 · 6 notes");
    expect(small).toHaveTextContent("SmallLevel 1 of 1 · 1 note");
    expect(big).toHaveAttribute("aria-pressed", "true");
    const calls = fetchMock.mock.calls.length;
    await userEvent.click(small);
    expect(small).toHaveAttribute("aria-pressed", "true");
    expect(outlineRows()).toEqual([["L0", "Small"], ["L1", "X"], ["L2", "Child"], ["L3", "Grand"]]);
    expect(screen.getByTestId("where")).toHaveTextContent("root=Evergreen%2FSmall.md");
    await waitFor(() => expect(fetchMock.mock.calls.length).toBeGreaterThan(calls));
    expect(within(screen.getByRole("list", { name: "In 2 trees" })).getAllByRole("button")[1]).toHaveAttribute("aria-pressed", "true");
  });

  it("shows a note in one tree as one card, not a button", async () => {
    renderApp(`/understand/hierarchy/focus?note=${encodeURIComponent(evg("One"))}`, {
      "/knowledge/hierarchy/focus": (url: URL) =>
        json({ path: url.searchParams.get("path"), paths: [smallPath], selected: 0, size: 0, relations_below: {}, below: [], cycles: [] }),
    });
    const cards = await screen.findByRole("list", { name: "Tree" });
    expect(cards).toHaveTextContent("SmallLevel 1 of 1 · 1 note");
    expect(within(cards).queryByRole("button")).not.toBeInTheDocument();
  });

  it("shows one ancestor with Up 1, and cuts the notes below with Down 1", async () => {
    await openX();
    const up = screen.getByRole("group", { name: "Ancestors" });
    await userEvent.click(within(up).getByRole("button", { name: "1" }));
    expect(within(up).getByRole("button", { name: "1" })).toHaveAttribute("aria-pressed", "true");
    expect(outlineRows().map((r) => r[1])).toEqual(["Mid", "X", "Child", "Grand"]);
    const down = screen.getByRole("group", { name: "Depth below" });
    await userEvent.click(within(down).getByRole("button", { name: "1" }));
    await waitFor(() => expect(outlineRows().map((r) => r[1])).toEqual(["Mid", "X", "Child"]));
    expect(screen.getByTestId("where")).toHaveTextContent("up=1&down=1");
    expect(screen.getByRole("button", { name: "▸ 2 below, beyond depth 1" })).toBeInTheDocument();
  });

  it("opens siblings after the row's subtree, the nearest level first, and a cut branch on its own", async () => {
    await openX();
    const more = screen.getAllByRole("button", { name: /\+1 sibling/ });
    expect(more).toHaveLength(2); // Mid's and the note's; the root has none
    await userEvent.click(more[0]);
    expect(more[0]).toHaveAttribute("aria-expanded", "true");
    expect(outlineRows()).toEqual([["L0", "Big"], ["L1", "Mid"], ["L2", "X"], ["L3", "Child"], ["L4", "Grand"], ["L1", "Mid two"]]);
    await userEvent.click(more[1]);
    expect(outlineRows().slice(-2)).toEqual([["L2", "Sib"], ["L1", "Mid two"]]);
    await userEvent.click(more[0]);
    expect(outlineRows().slice(-1)).toEqual([["L2", "Sib"]]);
    await userEvent.click(screen.getByRole("button", { name: "▸ 1 below, beyond depth 2" }));
    await waitFor(() => expect(outlineRows()).toContainEqual(["L5", "Deep"]));
  });

  it("collapses and expands a note's children from its marker", async () => {
    await openX();
    const child = screen.getByRole("button", { name: "Collapse Child" });
    expect(child).toHaveAttribute("aria-expanded", "true");
    await userEvent.click(child);
    expect(outlineRows().map((r) => r[1])).toEqual(["Big", "Mid", "X", "Child"]);
    const collapsed = screen.getByRole("button", { name: "Expand Child" });
    expect(collapsed).toHaveAttribute("aria-expanded", "false");
    expect(collapsed.closest("li")).toHaveTextContent("2 below");
    await userEvent.click(collapsed);
    expect(outlineRows().map((r) => r[1])).toEqual(["Big", "Mid", "X", "Child", "Grand"]);
    // A leaf and an ancestor have no toggle.
    expect(screen.queryByRole("button", { name: /Collapse (Grand|Mid|Big)/ })).not.toBeInTheDocument();
  });

  it("collapses everything below the focused note, keeping its opened siblings", async () => {
    await openX();
    await userEvent.click(screen.getAllByRole("button", { name: /\+1 sibling/ })[1]);
    await userEvent.click(screen.getByRole("button", { name: "Collapse X" }));
    expect(outlineRows().map((r) => r[1])).toEqual(["Big", "Mid", "X", "Sib"]);
    await userEvent.click(screen.getByRole("button", { name: "Expand X" }));
    expect(outlineRows().map((r) => r[1])).toEqual(["Big", "Mid", "X", "Child", "Grand", "Sib"]);
  });

  it("collapses a cut branch once it is opened", async () => {
    await openX();
    expect(screen.queryByRole("button", { name: "Collapse Grand" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "▸ 1 below, beyond depth 2" }));
    await waitFor(() => expect(outlineRows().map((r) => r[1])).toContain("Deep"));
    await userEvent.click(screen.getByRole("button", { name: "Collapse Grand" }));
    expect(outlineRows().map((r) => r[1])).not.toContain("Deep");
    await userEvent.click(screen.getByRole("button", { name: "Expand Grand" }));
    expect(outlineRows().map((r) => r[1])).toContain("Deep");
  });

  it("refocuses on a clicked note, keeping the tree", async () => {
    await openX("&root=" + encodeURIComponent(evg("Big")));
    const child = within(screen.getByRole("region", { name: "Tree around this note" })).getByRole("link", { name: "Child" });
    expect(child).toHaveAttribute("href", "/understand/hierarchy/focus?note=Evergreen%2FChild.md&root=Evergreen%2FBig.md");
  });

  it("says when a note is in no tree", async () => {
    renderApp(`/understand/hierarchy/focus?note=${encodeURIComponent(evg("Alone"))}`, { "/knowledge/hierarchy/focus": focusOf });
    expect(await screen.findByText(/Not in any hierarchy yet/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open its note page" })).toHaveAttribute("href", "/note?path=Evergreen%2FAlone.md");
    expect(screen.queryByRole("list", { name: "Tree" })).not.toBeInTheDocument();
  });

  it("goes to the index without a note, and keeps the Hierarchy tab current", async () => {
    renderApp("/understand/hierarchy/focus", { "/knowledge/hierarchy": index() });
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent(/^\/understand\/hierarchy$/));
    await openX();
    const tabs = screen.getAllByRole("navigation", { name: "Understand pages" }).at(-1)!;
    expect(within(tabs).getByRole("link", { name: "Hierarchy" })).toHaveAttribute("aria-current", "page");
  });
});

// --- Note page panel ---------------------------------------------------------------

const deepPath: S["TreePath"] = {
  root: evg("Top"), level: 3, tree_size: 9, tree_depth: 5,
  ancestors: [
    { path: evg("Top"), level: 0, relation: null, siblings: [] },
    { path: evg("Big"), level: 1, relation: "belong-to", siblings: [] },
    { path: evg("Mid"), level: 2, relation: "belong-to", siblings: [{ path: evg("Mid two"), relation: "belong-to" }] },
  ],
  note_relation: "instance-of",
  siblings: [],
};

const noteDetail = (path: string): S["NoteDetail"] => ({
  path, title: path.slice(10, -3), label: "Evergreen", subtype: "concept", aliases: [], tags: [], word_count: 3, is_empty: false,
  mtime: null, unresolved_targets: [], properties: {}, out_edges: [], in_edges: [], chunks: 0,
});

const side = (s: "north" | "south" | "west" | "east") => ({ side: s, name: s, rows: [], hints: [] });

const panelFocus = (url: URL) => {
  const path = url.searchParams.get("path")!;
  expect(url.searchParams.get("down")).toBe("2");
  if (path === evg("Grand")) {
    return json({ path, paths: [], selected: null, size: 1, relations_below: {}, cycles: [],
                  below: [{ path: evg("Deep"), relation: "belong-to", level: 1, size: 0, truncated: false, children: [] }] });
  }
  if (path === evg("Cyc")) {
    return json({ path, paths: [], selected: null, size: 0, relations_below: {}, below: [], cycles: [[evg("Cyc"), evg("Other")]] });
  }
  return json({ path, paths: [deepPath, smallPath], selected: 0, size: 3, relations_below: {}, below: below["2"], cycles: [] });
};

const openNote = async (name: string) => {
  const path = evg(name);
  renderApp(`/note?path=${encodeURIComponent(path)}`, {
    "/note": (url: URL) => json(noteDetail(url.searchParams.get("path")!)),
    "/note/compass": (url: URL) => json({
      path: url.searchParams.get("path"), title: name, label: "Evergreen", subtype: null,
      north: side("north"), south: side("south"), west: side("west"), east: side("east"),
      links_out: [], links_in: [], other: [], unresolved: [],
    }),
    "/knowledge/most-wanted": [],
    "/neighbourhood": { center: path, nodes: [], edges: [], truncated: false },
    "/knowledge/hierarchy/focus": panelFocus,
  });
  const panel = await screen.findByRole("region", { name: "Hierarchy" });
  return panel;
};

const panelRows = (panel: HTMLElement) =>
  within(panel).getAllByRole("listitem").filter((li) => li.classList.contains("outline-row")).map((li) =>
    li.querySelector(".outline-note a, .outline-note strong, a")!.textContent);

describe("Hierarchy panel on the note page", () => {
  it("shows 2 levels up with the rest counted, 2 levels down, and names opening their note pages", async () => {
    const panel = await openNote("X");
    await within(panel).findByText("X", { selector: "strong" });
    expect(panelRows(panel)).toEqual(["1 more above", "Big", "Mid", "X", "Child", "Grand"]);
    const focusX = "/understand/hierarchy/focus?note=Evergreen%2FX.md&root=Evergreen%2FTop.md";
    expect(within(panel).getByRole("link", { name: "1 more above" })).toHaveAttribute("href", focusX);
    expect(within(panel).getByRole("link", { name: "Open in Hierarchy" })).toHaveAttribute("href", focusX);
    expect(within(panel).getByRole("link", { name: "Mid" })).toHaveAttribute("href", "/note?path=Evergreen%2FMid.md");
    expect(within(panel).getByRole("link", { name: "Child" })).toHaveAttribute("href", "/note?path=Evergreen%2FChild.md");
    await userEvent.click(within(panel).getByRole("button", { name: /\+1 sibling/ }));
    expect(within(panel).getByRole("link", { name: "Mid two" })).toHaveAttribute("href", "/note?path=Evergreen%2FMid%20two.md");
  });

  it("switches tree from the cards without changing the URL, and opens a cut branch on its own", async () => {
    const panel = await openNote("X");
    const cards = await within(panel).findByRole("list", { name: "In 2 trees" });
    const [, small] = within(cards).getAllByRole("button");
    await userEvent.click(small);
    expect(small).toHaveAttribute("aria-pressed", "true");
    expect(panelRows(panel)).toEqual(["Small", "X", "Child", "Grand"]);
    expect(screen.getByTestId("where")).toHaveTextContent(/^\/note\?path=Evergreen%2FX\.md$/);
    expect(within(panel).getByRole("link", { name: "Open in Hierarchy" })).toHaveAttribute(
      "href", "/understand/hierarchy/focus?note=Evergreen%2FX.md&root=Evergreen%2FSmall.md",
    );
    await userEvent.click(within(panel).getByRole("button", { name: "▸ 1 below, beyond depth 2" }));
    await waitFor(() => expect(panelRows(panel)).toContain("Deep"));
  });

  it("says when a note is in no tree, with its cycle when it is in one", async () => {
    const panel = await openNote("Cyc");
    expect(await within(panel).findByText("Not in any hierarchy yet.")).toBeInTheDocument();
    expect(within(panel).queryByRole("link", { name: "Open in Hierarchy" })).not.toBeInTheDocument();
    const cycle = within(panel).getByRole("status", { name: "Cycles" });
    expect(within(cycle).getAllByRole("link")[1]).toHaveAttribute("href", "/note?path=Evergreen%2FOther.md");
  });
});
