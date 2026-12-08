import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { S } from "../api/client";
import { renderApp } from "./helpers";

vi.mock("../components/GraphView", () => ({ GraphView: () => <div data-testid="graph" /> }));

afterEach(() => vi.unstubAllGlobals());

const note: S["NoteDetail"] = {
  path: "Evergreen/Mid.md", title: "Mid", label: "Evergreen", subtype: "concept", aliases: ["middle"], tags: ["evergreen/concept"],
  word_count: 12, is_empty: false, mtime: "2026-11-20T10:00:00Z", unresolved_targets: ["missing note"],
  properties: { source_url: "https://example.org" },
  out_edges: [
    { type: "BELONG_TO", notes: [{ path: "Evergreen/Root.md", title: "Root", label: "Evergreen", count: null }] },
    { type: "LINKS_TO", notes: [{ path: "Evergreen/Root.md", title: "Root", label: "Evergreen", count: 1 }] },
  ],
  in_edges: [
    { type: "INSTANCE_OF", notes: [{ path: "Evergreen/Inst.md", title: "Inst", label: "Evergreen", count: null }] },
    { type: "LINKS_TO", notes: [{ path: "Evergreen/Inst.md", title: "Inst", label: "Evergreen", count: 3 }] },
  ],
  chunks: 1,
};

const notePage = {
  "/note": note,
  "/knowledge/most-wanted": [{ target: "missing note", notes: 2, sources: [] }],
  "/knowledge/hierarchy": { roots: [], cycles: [], several_parents: [], edges: [] },
  "/neighbourhood": { center: "Evergreen/Mid.md", nodes: [], edges: [], truncated: false },
};

describe("note page", () => {
  it("lists edges out and in by type, typed relations first in the vault's form", async () => {
    renderApp(`/note?path=${encodeURIComponent("Evergreen/Mid.md")}`, notePage);
    const out = await screen.findByRole("region", { name: "Out" });
    const inn = screen.getByRole("region", { name: "In" });
    expect(within(out).getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(["belong-to 1", "LINKS_TO 1"]);
    expect(within(inn).getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(["instance-of 1", "LINKS_TO 1"]);
    expect(within(inn).getByText("×3")).toBeInTheDocument();
    expect(screen.getByText("wanted by 2 notes")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "https://example.org" })).toBeInTheDocument();
  });

  it("links each side's edges to the Edges page", async () => {
    renderApp(`/note?path=${encodeURIComponent("Evergreen/Mid.md")}`, notePage);
    const out = await screen.findByRole("region", { name: "Out" });
    expect(within(out).getByRole("link", { name: "All 2 out" })).toHaveAttribute("href", "/edges?from=Evergreen%2FMid.md");
    expect(screen.getByRole("link", { name: "All 2 in" })).toHaveAttribute("href", "/edges?to=Evergreen%2FMid.md");
  });

  it("marks each note's type with a short tag, and keys the graph's colours with the same tags", async () => {
    const graph = {
      center: "Evergreen/Mid.md", truncated: false, edges: [],
      nodes: [{ path: "Evergreen/Mid.md", label: "Evergreen", ring: 0 }, { path: "Evergreen/Root.md", label: "Evergreen", ring: 1 }],
    };
    renderApp(`/note?path=${encodeURIComponent("Evergreen/Mid.md")}`, { ...notePage, "/neighbourhood": graph });
    const out = await screen.findByRole("region", { name: "Out" });
    const mark = within(out).getAllByRole("img", { name: "Evergreen" })[0];
    expect(mark).toHaveAttribute("data-abbr", "EVG");
    expect(mark).toHaveAttribute("title", "Evergreen");
    const key = await screen.findByRole("list", { name: "Note types" });
    expect(within(key).getAllByRole("listitem").map((li) => [li.querySelector("[data-abbr]")?.getAttribute("data-abbr"), li.textContent?.trim()]))
      .toEqual([["EVG", "Evergreen"], ["LIT", "Literature"], ["REF", "Reference"], ["ART", "Artifact"]]);
  });

  it("caps Out and In at a fixed height, scrolling inside (.edge-panel in styles.css)", async () => {
    renderApp(`/note?path=${encodeURIComponent("Evergreen/Mid.md")}`, notePage);
    const out = await screen.findByRole("region", { name: "Out" });
    expect(out).toHaveClass("edge-panel");
    expect(screen.getByRole("region", { name: "In" })).toHaveClass("edge-panel");
  });

  it("shows the breadcrumb of the page the note was opened from", async () => {
    renderApp(`/note?path=${encodeURIComponent("Evergreen/Mid.md")}`, notePage);
    const crumb = await screen.findByRole("navigation", { name: "Breadcrumb" });
    expect(within(crumb).getByRole("link", { name: "Home" })).toBeInTheDocument();
  });

  it("shows a 404 from the API as a message", async () => {
    renderApp(`/note?path=nope.md`, {
      ...notePage,
      "/note": () => new Response(JSON.stringify({ detail: "no note at nope.md" }), { status: 404 }),
    });
    expect(await screen.findByText("no note at nope.md")).toBeInTheDocument();
  });
});

describe("search page", () => {
  it("shows the API's 503 message instead of an empty list", async () => {
    renderApp("/recall/search?q=craving", {
      "/search": () => new Response(JSON.stringify({ detail: "no chunk_embedding index yet: run `vaultgraph embed` first" }), { status: 503 }),
    });
    expect(await screen.findByText("no chunk_embedding index yet: run `vaultgraph embed` first")).toBeInTheDocument();
  });

  it("highlights the query words in Words mode", async () => {
    renderApp("/recall/search?q=phin&mode=text", {
      "/search": [{ path: "Evergreen/Cà phê.md", uid: "c:0", heading_path: "Notes", text: "Brewed with a phin filter.", score: 1.2 }],
    });
    expect(await screen.findByText("phin", { selector: "mark" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Words" })).toHaveAttribute("aria-pressed", "true");
  });
});
