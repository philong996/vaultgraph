import { fireEvent, screen, waitFor, within } from "@testing-library/react";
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

const place = (topic: string, subtopic: string | null = null): S["NotePlace"] => ({
  topic: { key: `${topic}.md`, label: topic }, subtopic: subtopic ? { key: `${subtopic}.md`, label: subtopic } : null,
});
const linkedNote = (title: string, label: string, subtype: string | null, relations: [string, "relation" | "frontmatter" | "link", "out" | "in" | "both"][],
                    at: S["NotePlace"] | null, sections = ["Notes"]): S["LinkedNote"] => ({
  path: `${label}/${title}.md`, title, label, subtype, sections, place: at,
  relations: relations.map(([name, kind, direction]) => ({ name, kind, direction })),
});
const linked: S["LinkedNotes"] = {
  path: "Evergreen/Mid.md", title: "Mid", links_to: 1, linked_from: 4,
  notes: [
    linkedNote("Root", "Evergreen", "concept", [["belong-to", "relation", "out"]], place("Tea", "Pots")),
    linkedNote("Ann", "Reference", "person", [["authored-by", "frontmatter", "out"]], place("Tea", "Leaves"), ["frontmatter: author"]),
    linkedNote("Sky book", "Literature", null, [["link", "link", "in"]], place("Stars", "Moons"), [""]),
    linkedNote("Star story", "Literature", "article", [["link", "link", "both"]], place("Stars", "Suns"), ["Content"]),
    linkedNote("Loose", "Literature", "article", [["link", "link", "in"]], null),
  ],
  topic: {
    ...place("Tea", "Pots"), links_inside: 2, topic_links_inside: 9, links_outside: 3, topic_links_outside: 6,
    bridges: [{ topic: { key: "Stars.md", label: "Stars" }, notes: ["Literature/Sky book.md", "Literature/Star story.md"] }],
    nearby: [{ kind: "subtopic", key: "Water.md", label: "Water" }, { kind: "topic", key: "Clay.md", label: "Clay" }],
  },
};

const notePage = {
  "/note": note,
  "/note/linked": linked,
  "/knowledge/bridge-notes": {
    rows: [
      { path: "Evergreen/Mid.md", kind: "Main exit", rank: 1, connects: [] },
      { path: "Literature/Sky book.md", kind: "Key connector", rank: 2, connects: [{ topic: { key: "Tea.md", label: "Tea" } }, { topic: { key: "Clay.md", label: "Clay" } }] },
      { path: "Literature/Star story.md", kind: "Local note", rank: 3, connects: [{ topic: { key: "Tea.md", label: "Tea" } }] },
    ],
  },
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
    await screen.findByRole("region", { name: "Topic" });
    const titles = screen.getAllByRole("region").map((r) => r.getAttribute("aria-labelledby") && within(r).queryAllByRole("heading", { level: 2 })[0]?.textContent);
    expect(titles.filter((t) => ["Topic", "Relations", "Linked notes", "Hierarchy", "Similar notes", "Neighbourhood"].includes(t || "")))
      .toEqual(["Topic", "Relations", "Linked notes", "Hierarchy", "Similar notes", "Neighbourhood"]);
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

  it("shows an empty side with its questions, and no links that aren't relations", async () => {
    const panel = await openMid();
    const east = await screen.findByRole("region", { name: "Contrasts" });
    expect(east).toHaveClass("is-empty");
    expect(within(east).getByText("What is the opposite of this idea? What idea competes with it?")).toBeInTheDocument();
    expect(within(east).getByTitle("0 notes")).toHaveTextContent("0");
    for (const gone of ["Plain", "Ann", "missing note"]) expect(within(panel).queryByText(gone)).not.toBeInTheDocument();
  });

  it("counts each linked note once in the header, linking to the Edges page", async () => {
    const panel = await openMid();
    expect(await within(panel).findByRole("link", { name: "Links to 1 note" })).toHaveAttribute("href", "/edges?from=Evergreen%2FMid.md");
    expect(within(panel).getByRole("link", { name: "Linked from 4 notes" })).toHaveAttribute("href", "/edges?to=Evergreen%2FMid.md");
  });

  it("lists the properties, tags, and path under the note's name, closed at first", async () => {
    await openMid();
    const facts = screen.getByText("Properties").closest("details")!;
    expect(facts.closest("header")).toContainElement(screen.getByRole("heading", { level: 1 }));
    expect(facts).not.toHaveAttribute("open");
    const rows = [...facts.querySelectorAll("dl > div")].map((d) => [...d.children].map((c) => c.textContent));
    expect(rows[0]).toEqual(["aliases", "middle"]);
    expect(rows.slice(-2)).toEqual([["tags", "evergreen/concept"], ["path", "Evergreen/Mid.md"]]);
    expect(facts.querySelector("summary")).toHaveTextContent(`Properties ${rows.length}`);
    expect(screen.queryByText(/^Tags:/)).not.toBeInTheDocument();
  });

  it("has only the path in Properties when the note has nothing else", async () => {
    renderApp(`/note?path=${encodeURIComponent("Evergreen/Mid.md")}`, { ...notePage, "/note": { ...note, aliases: [], tags: [], properties: {} } });
    const facts = (await screen.findByText("Properties")).closest("details")!;
    expect([...facts.querySelectorAll("dl > div")].map((d) => d.textContent)).toEqual(["pathEvergreen/Mid.md"]);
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

  const openLinked = async () => {
    await openMid();
    await screen.findByRole("heading", { name: "Evergreen 1" }); // loaded, not the panel's "Loading…"
    return screen.getByRole("region", { name: "Linked notes" });
  };
  const listed = (panel: HTMLElement) => within(panel).queryAllByRole("row").filter((r) => within(r).queryAllByRole("cell").length)
    .map((r) => within(r).getAllByRole("cell").map((c) => c.textContent));

  it("lists each linked note once, by type and subtype, closed at first", async () => {
    const panel = await openLinked();
    expect(within(panel).getAllByRole("heading").map((h) => h.textContent)).toEqual([
      "Linked notes", "Evergreen 1", "concept 1", "Literature 3", "article 2", "no subtype 1", "Reference 1", "person 1", "Not written yet",
    ]);
    expect(listed(panel)).toEqual([]);
    fireEvent.click(within(panel).getByRole("button", { name: "Expand all" }));
    expect(listed(panel)).toEqual([
      ["Root", "→ belong-to", "Tea › Pots", "Notes"],
      ["Star story", "↔ link", "Stars › Suns", "Content"],
      ["Loose", "← link", "no topic", "Notes"],
      ["Sky book", "← link", "Stars › Moons", "top of note"],
      ["Ann", "→ authored-by", "Tea › Leaves", "frontmatter"],
    ]);
    expect(within(panel).getByText("wanted by 2 notes")).toBeInTheDocument();
  });

  it("draws the map: a dot per linked note in a topic, with its title on hover or focus only", async () => {
    await openMid();
    const map = await screen.findByRole("group", { name: "Map of the 4 linked notes by topic and subtopic" });
    expect(within(map).getAllByRole("link").map((l) => l.getAttribute("aria-label"))).toEqual(["Root", "Ann", "Sky book", "Star story"]);
    expect(within(map).getAllByRole("button").map((b) => b.getAttribute("aria-label"))).toEqual([
      "Topic Tea, 2 notes", "Topic Stars, 2 notes",
      "Subtopic Pots, 1 note", "Subtopic Leaves, 1 note", "Subtopic Moons, 1 note", "Subtopic Suns, 1 note", "Bridge to Stars, 2 notes",
    ]);
    expect(within(map).getByText("belong-to")).toBeInTheDocument();
    expect(map.querySelectorAll(".territory-link.is-solid polygon")).toHaveLength(1); // one arrowhead: this note wrote it
    expect(within(map).queryByText("authored-by")).not.toBeInTheDocument();
    const dot = within(map).getByRole("link", { name: "Sky book" });
    expect(dot).toHaveAttribute("href", "/note?path=Literature%2FSky%20book.md");
    expect(within(map).queryByText("Sky book")).not.toBeInTheDocument();
    fireEvent.focus(dot);
    expect(within(map).getByText("Sky book")).toBeInTheDocument();
    fireEvent.blur(dot);
    expect(within(map).queryByText("Sky book")).not.toBeInTheDocument();
    expect(screen.getByText("1 linked note is in no topic, so not on the map.")).toBeInTheDocument();
  });

  it("shows the topic's stats, links to it, and hides the nearby topics", async () => {
    await openMid();
    const panel = await screen.findByRole("region", { name: "Topic" });
    expect(within(panel).getByText("Topic › subtopic").nextElementSibling).toHaveTextContent("Tea › Pots");
    expect(within(panel).getByText("Links inside the topic").nextElementSibling).toHaveTextContent("2 of 9");
    expect(within(panel).getByText("Links to other topics").nextElementSibling).toHaveTextContent("3 of 6");
    expect(within(panel).getByRole("link", { name: "Open topic" })).toHaveAttribute("href", "/understand/topic-clusters?topic=Tea.md");
    expect(within(panel).getByText("Clay")).toHaveAttribute("class", "territory-line");
    expect(within(panel).getByText("Water")).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("checkbox", { name: "Show nearby topics" }));
    expect(within(panel).queryByText("Clay")).not.toBeInTheDocument();
    expect(within(panel).queryByText("Water")).not.toBeInTheDocument();
  });

  it("tells about a topic, a subtopic, or a nearby one while its name is hovered", async () => {
    const sub = (label: string, size: number) => ({ key: `${label}.md`, label, label_type: null, size, by_label: { Evergreen: size }, links_inside: 4 });
    const topic = (label: string, size: number, subtopics: object[] = []) => ({ ...sub(label, size), by_label: { Evergreen: 2, Literature: size - 2 }, links_outside: 6, subtopics });
    renderApp(`/note?path=${encodeURIComponent("Evergreen/Mid.md")}`, {
      ...notePage,
      "/knowledge/topic-map": { topics: [topic("Tea", 12, [sub("Pots", 5), sub("Water", 3)]), topic("Stars", 9), topic("Clay", 7)], edges: [{ a: "Clay.md", b: "Tea.md", pairs: 8 }] },
    });
    const map = await screen.findByRole("group", { name: /^Map of/ });
    await waitFor(() => {
      fireEvent.mouseEnter(within(map).getByText("Clay").parentElement!);
      expect(screen.getByRole("tooltip")).toHaveTextContent("7: 2 Evergreen, 5 Literature");
    });
    const card = () => screen.getByRole("tooltip").textContent;
    expect(card()).toContain("Links4 inside, 6 to other topics, 8 of them to Tea");
    expect(card()).toContain("No link with this note.");
    fireEvent.mouseLeave(within(map).getByText("Clay").parentElement!);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();

    fireEvent.mouseEnter(within(map).getByRole("button", { name: "Topic Tea, 2 notes" }));
    expect(card()).toContain("SubtopicsPots (5), Water (3)");
    expect(card()).toContain("This note is in it. 2 notes linked with this note.");
    fireEvent.mouseEnter(map.querySelectorAll(".territory-province.is-muted")[0]); // anywhere on a nearby one
    expect(card()).toContain("WaterSubtopic of Tea");
    fireEvent.keyDown(map, { key: "Escape" });
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("filters the list by a topic or a subtopic picked on the map", async () => {
    const panel = await openLinked();
    const pick = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
    pick("Topic Stars, 2 notes");
    expect(screen.getByRole("button", { name: "Topic Stars, 2 notes" })).toHaveAttribute("aria-pressed", "true");
    expect(within(panel).getByText("2 of 5")).toBeInTheDocument();
    expect(within(panel).getByText("Topic: Stars")).toBeInTheDocument();
    expect(listed(panel).map((r) => r[0])).toEqual(["Star story", "Sky book"]); // its groups open
    pick("Subtopic Moons, 1 note");
    expect(within(panel).getByText("Subtopic: Moons")).toBeInTheDocument();
    expect(listed(panel).map((r) => r[0])).toEqual(["Sky book"]);
    pick("Subtopic Moons, 1 note"); // the same again clears it, back to the start
    expect(within(panel).queryByText("Subtopic: Moons")).not.toBeInTheDocument();
    expect(listed(panel)).toEqual([]);
    pick("Topic Tea, 2 notes");
    fireEvent.click(within(panel).getByRole("button", { name: "Clear the filter Topic: Tea" }));
    expect(listed(panel)).toEqual([]);
  });

  it("says what kind of bridge the note is, its rank, and the notes behind each pair of topics", async () => {
    await openMid();
    const bridge = await screen.findByRole("region", { name: "Bridge" });
    expect(await within(bridge).findByRole("heading", { name: "Bridge: Main exit · rank 1 of 3" })).toBeInTheDocument();
    const pair = within(bridge).getByText("Tea → Stars").closest("details")!;
    expect(pair.querySelector("summary")).toHaveTextContent("Tea → Stars 2 links");
    expect(pair).not.toHaveAttribute("open");
    const marker = screen.getByRole("button", { name: "Bridge to Stars, 2 notes" });
    fireEvent.click(marker); // opens its pair and points it out
    expect(pair).toHaveAttribute("open");
    expect(pair).toHaveAttribute("aria-current", "true");
    // Its subtype, or its type without one, its own kind, and a third topic it connects.
    expect(within(pair).getAllByRole("listitem").map((l) => l.textContent)).toEqual(["Sky bookLiteratureKey connectoralso connects Clay", "Star storyarticleLocal note"]);
    expect(within(pair).getByRole("link", { name: "Sky book" })).toHaveAttribute("href", "/note?path=Literature%2FSky%20book.md");
    expect(within(bridge).getByRole("link", { name: "Details in Bridge notes" })).toHaveAttribute("href", "/understand/bridge-notes?detail=Evergreen%2FMid.md");
    fireEvent.click(marker);
    expect(pair).not.toHaveAttribute("open");
    expect(pair).not.toHaveAttribute("aria-current");
  });

  it("has no Topic panel for a note in no topic, and no list without links", async () => {
    renderApp(`/note?path=${encodeURIComponent("Evergreen/Mid.md")}`, {
      ...notePage, "/note": { ...note, unresolved_targets: [] }, "/note/linked": { ...linked, notes: [], links_to: 0, linked_from: 0, topic: null },
    });
    await screen.findByRole("region", { name: "Relations" });
    await waitFor(() => expect(screen.queryByRole("region", { name: "Linked notes" })).not.toBeInTheDocument());
    expect(screen.queryByRole("region", { name: "Topic" })).not.toBeInTheDocument();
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
