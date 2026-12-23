import { fireEvent, screen, within } from "@testing-library/react";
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
    { type: "BELONG_TO", notes: [{ path: "Evergreen/Root.md", title: "Root", label: "Evergreen", subtype: "concept", count: null }] },
    { type: "LINKS_TO", notes: [{ path: "Evergreen/Root.md", title: "Root", label: "Evergreen", subtype: "concept", count: 1 }] },
  ],
  in_edges: [
    { type: "INSTANCE_OF", notes: [{ path: "Evergreen/Inst.md", title: "Inst", label: "Evergreen", subtype: "concept", count: null }] },
    { type: "LINKS_TO", notes: [{ path: "Evergreen/Inst.md", title: "Inst", label: "Evergreen", subtype: "concept", count: 3 }] },
  ],
  chunks: 1,
};

const side = (s: "north" | "south" | "west" | "east", name: string, rows: S["CompassRow"][] = [], questions: string[] = []) =>
  ({ side: s, name, rows, questions });
const evg = (title: string, subtype: string | null = "concept", count: number | null = null): S["EdgeNote"] =>
  ({ path: `Evergreen/${title}.md`, title, label: "Evergreen", subtype, count });

const compass: S["Compass"] = {
  path: "Evergreen/Mid.md", title: "Mid", label: "Evergreen", subtype: "concept",
  north: side("north", "Broader", [{ relation: "belong-to", direction: "out", label: "Belongs to", notes: [evg("Root")] }]),
  south: side("south", "Narrower", [{ relation: "instance-of", direction: "in", label: "Examples", notes: [evg("Inst")] }]),
  west: side("west", "Related", [
    { relation: "similar-to", direction: "both", label: "Similar to", notes: [evg("Twin", "argument")] },
    { relation: "support", direction: "out", label: "Supports", notes: [evg("Claim")] },
    { relation: "support", direction: "in", label: "Supported by", notes: [evg("Evidence"), evg("Twin", "argument")] },
  ]),
  east: side("east", "Contrasts", [], ["What is the opposite of this idea?", "What idea competes with it?"]),
  links_out: [evg("Plain", null, 3)],
  links_in: [],
  other: [{ relation: "authored-by", direction: "out", label: "authored-by",
            notes: [{ path: "Reference/Ann.md", title: "Ann", label: "Reference", subtype: "person", count: null }] }],
  unresolved: ["missing note"],
};

const notePage = {
  "/note": note,
  "/note/compass": compass,
  "/knowledge/most-wanted": [{ target: "missing note", notes: 2, sources: [] }],
  "/neighbourhood": { center: "Evergreen/Mid.md", nodes: [], edges: [], truncated: false },
  "/knowledge/hierarchy/focus": { path: "Evergreen/Mid.md", paths: [], selected: null, size: 0, relations_below: {}, below: [], cycles: [] },
};

const openMid = async () => {
  renderApp(`/note?path=${encodeURIComponent("Evergreen/Mid.md")}`, notePage);
  return screen.findByRole("region", { name: "Relations" });
};

describe("note page", () => {
  it("shows the relations as a compass, in place of Out, In, and the missing links", async () => {
    await openMid();
    expect(screen.queryByRole("region", { name: "Out" })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "In" })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Links that don't exist" })).not.toBeInTheDocument();
    // Relations, then Hierarchy, then Similar notes.
    const titles = screen.getAllByRole("region").map((r) => r.getAttribute("aria-labelledby") && within(r).queryAllByRole("heading", { level: 2 })[0]?.textContent);
    expect(titles.indexOf("Hierarchy")).toBe(titles.indexOf("Relations") + 1);
    expect(titles.indexOf("Similar notes")).toBe(titles.indexOf("Hierarchy") + 1);
    expect(await within(screen.getByRole("region", { name: "Hierarchy" })).findByText("Not in any hierarchy yet.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "https://example.org" })).toBeInTheDocument();
  });

  it("puts each note on its side as a chip with its subtype, opening its note page", async () => {
    await openMid();
    const north = await screen.findByRole("region", { name: "Broader" });
    expect(within(north).getByRole("heading", { level: 4 })).toHaveTextContent("Belongs to");
    const root = within(north).getByRole("link", { name: /^Root/ });
    expect(root).toHaveTextContent(/^Rootconcept$/); // title and subtype, no "·", no type tag
    expect(root).toHaveAttribute("href", "/note?path=Evergreen%2FRoot.md");
    expect(within(north).queryByRole("img")).not.toBeInTheDocument();
    const south = screen.getByRole("region", { name: "Narrower" });
    expect(within(south).getByRole("heading", { level: 4 })).toHaveTextContent("Examples");
    expect(within(south).getByRole("link", { name: /^Inst/ })).toBeInTheDocument();
  });

  it("marks on the sides which note wrote a relation, and counts each side's notes", async () => {
    await openMid();
    const west = await screen.findByRole("region", { name: "Related" });
    expect(within(west).getAllByRole("heading", { level: 4 }).map((h) => h.textContent)).toEqual([
      "Similar to", "Supports →", "← Supported by",
    ]);
    // Twin shows under two relations but is one note.
    expect(within(west).getByTitle("3 notes")).toHaveTextContent("3");
    expect(within(screen.getByRole("region", { name: "Narrower" })).getByRole("heading", { level: 4 })).toHaveTextContent(/^Examples$/);
  });

  it("shows the note in the centre with its type and subtype", async () => {
    await openMid();
    const centre = await screen.findByLabelText("This note");
    expect(within(centre).getByText("Mid")).toBeInTheDocument();
    expect(within(centre).getByText("Evergreen")).toHaveClass("badge", "label-evergreen");
    expect(within(centre).getByText("concept")).toHaveClass("badge");
  });

  it("shows an empty side as its header only, and the links on no side under the compass", async () => {
    await openMid();
    const east = await screen.findByRole("region", { name: "Contrasts" });
    expect(east).toHaveClass("is-empty");
    expect(within(east).queryByText("What is the opposite of this idea?")).not.toBeInTheDocument();
    expect(within(east).queryByRole("listitem")).not.toBeInTheDocument();
    expect(within(east).getByTitle("0 notes")).toHaveTextContent("0");
    const other = screen.getByRole("region", { name: "Other links" });
    expect(within(other).getByRole("heading", { name: "authored-by →" })).toBeInTheDocument();
    expect(within(other).getByRole("link", { name: /^Ann/ })).toHaveTextContent(/^Annperson$/);
    const missing = screen.getByRole("region", { name: "Not written yet" });
    expect(within(missing).getByText("missing note")).toBeInTheDocument();
    expect(within(missing).getByText("wanted by 2 notes")).toBeInTheDocument();
  });

  it("groups the plain links by note type, closed at first, one open at a time", async () => {
    const of = (label: string | null, title: string): S["EdgeNote"] => ({ path: `${title}.md`, title, label, subtype: null, count: 1 });
    renderApp(`/note?path=${encodeURIComponent("Evergreen/Mid.md")}`, {
      ...notePage,
      "/note/compass": { ...compass, links_in: [of(null, "Loose"), of("Literature", "Book A"), of("Literature", "Book B"), of("Evergreen", "Idea")] },
    });
    const plain = await screen.findByRole("region", { name: "Plain links" });
    expect(screen.queryByText("Linked, no relation yet")).not.toBeInTheDocument();
    expect(within(plain).getAllByRole("heading").map((h) => h.textContent)).toEqual(["Plain links to →", "← Plain links from"]);
    expect(within(plain).queryByRole("link")).not.toBeInTheDocument();
    const buttons = within(plain).getAllByRole("button");
    expect(buttons.map((b) => b.textContent)).toEqual(["▸ Evergreen 1", "▸ Evergreen 1", "▸ Literature 2", "▸ Other 1"]);
    const links = () => within(plain).queryAllByRole("link").map((l) => l.textContent);

    fireEvent.click(buttons[2]);
    expect(buttons[2]).toHaveAttribute("aria-expanded", "true");
    expect(links()).toEqual(["Book A", "Book B"]);
    fireEvent.click(buttons[1]);
    expect(buttons[2]).toHaveAttribute("aria-expanded", "false");
    expect(links()).toEqual(["Idea"]);
    fireEvent.click(buttons[1]);
    expect(links()).toEqual([]);
    fireEvent.click(buttons[0]);
    expect(links()).toEqual(["Plain×3"]);
  });

  it("links the note's edges to the Edges page", async () => {
    const panel = await openMid();
    expect(within(panel).getByRole("link", { name: "All 2 out" })).toHaveAttribute("href", "/edges?from=Evergreen%2FMid.md");
    expect(within(panel).getByRole("link", { name: "All 2 in" })).toHaveAttribute("href", "/edges?to=Evergreen%2FMid.md");
  });

  it("keys the graph's colours with the type tags", async () => {
    const graph = {
      center: "Evergreen/Mid.md", truncated: false, edges: [],
      nodes: [{ path: "Evergreen/Mid.md", label: "Evergreen", ring: 0 }, { path: "Evergreen/Root.md", label: "Evergreen", ring: 1 }],
    };
    renderApp(`/note?path=${encodeURIComponent("Evergreen/Mid.md")}`, { ...notePage, "/neighbourhood": graph });
    const key = await screen.findByRole("list", { name: "Note types" });
    expect(within(key).getAllByRole("listitem").map((li) => [li.querySelector("[data-abbr]")?.getAttribute("data-abbr"), li.textContent?.trim()]))
      .toEqual([["EVG", "Evergreen"], ["LIT", "Literature"], ["REF", "Reference"], ["ART", "Artifact"]]);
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
