import { createEvent, fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { S } from "../api/client";
import { layoutTerritory } from "../components/territory/territoryLayout";
import { problems } from "../components/territory/check";
import { topicTerritory } from "../pages/understand/topicMap/territoryData";
import { byLinks, renderApp } from "./helpers";

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

const path = (title: string) => `Evergreen/${title}.md`;
const note = (title: string): S["TopicNote"] => ({ path: path(title), title, label: "Evergreen", subtype: "concept", links: 1 });
const topic = (label: string, titles: string[], subtopics: S["Topic"][] = []): S["Topic"] => ({
  key: path(titles[0]), label, label_type: "Evergreen", size: titles.length, by_label: { Evergreen: titles.length },
  links_inside: titles.length, links_outside: 3, naming: byLinks(), notes: titles.map(note), subtopics,
  no_subtopic: subtopics.length ? titles.length - subtopics.reduce((n, s) => n + s.size, 0) : 0,
});
const tea = topic("Tea", ["Leaf", "Pot", "Water", "Cup", "Steam"], [topic("Brewing", ["Leaf", "Pot"]), topic("Serving", ["Water", "Cup"])]);
const sky = topic("Sky", ["Star", "Moon", "Cloud", "Sun"], [topic("Night", ["Star", "Moon"]), topic("Day", ["Cloud", "Sun"])]);
const clay = topic("Clay", ["Kiln", "Glaze"]);
const alone = topic("Alone", ["Rail", "Tunnel"]);
const clusters: S["TopicClusters"] = { topics: [tea, sky, clay, alone], in_topics: 13, in_small_groups: 0, small_groups: 0, no_links: 0, error: null };

const edge = (a: S["Topic"], b: S["Topic"], pairs: number): S["TopicEdge"] =>
  ({ a: a.key, b: b.key, pairs, relationships: pairs, by_kind: { relation: 0, frontmatter: 0, link: pairs }, normalized: 0.1 });
const map: S["TopicMap"] = {
  topics: clusters.topics.map(({ notes: _, no_subtopic: __, ...t }) => t),
  edges: [edge(sky, tea, 3), edge(clay, tea, 1), edge(clay, sky, 1)],
  summary: { topics: 4, linked_pairs: 3, possible_pairs: 6, standing_alone: 1 }, error: null,
};
const ref = (t: S["Topic"]) => ({ key: t.key, label: t.label });
const bridge = (title: string, of: S["Topic"], connects: [S["Topic"], string[]][]): S["BridgeNote"] => ({
  ...note(title), rank: 1, topic: ref(of), paths: 0, spread: 0, linked: 2, kind: "Local note",
  connects: connects.map(([t, titles]) => ({ topic: ref(t), notes: titles.map(note) })),
});
const bridges: S["BridgeNotes"] = {
  rows: [
    bridge("Steam", tea, [[sky, ["Cloud", "Star"]]]), bridge("Water", tea, [[sky, ["Cloud"]], [clay, ["Kiln"]]]),
    bridge("Moon", sky, [[clay, ["Glaze"]]]), // not one of Tea's links
  ],
  cutoffs: null, ranked: 11, error: null,
};
const data = (t: S["Topic"]) => topicTerritory(t, clusters, map, bridges.rows);

describe("a topic as map data", () => {
  it("has every note of the topic in its subtopic, and each linked note once in its own topic", () => {
    const d = data(tea);
    expect(d.continents.map((c) => [c.name, c.count])).toEqual([["Tea", 5], ["Sky", 2], ["Clay", 1]]);
    expect(d.provinces.map((p) => [p.name, p.count])).toEqual([["Brewing", 2], ["Serving", 2], ["In no subtopic", 1], ["Night", 1], ["Day", 1], [null, 1]]);
    expect(d.dots.map((x) => x.title)).toEqual(["Leaf", "Pot", "Water", "Cup", "Steam", "Star", "Cloud", "Kiln"]);
    expect(d.lines.map((l) => l.marker)).toEqual([3, 1]); // the topic map's pairs
    expect(problems(d, layoutTerritory(d))).toEqual([]);
  });

  it("puts linked notes nearer, on the same places", () => {
    const edge = { source: path("Leaf"), target: path("Star"), type: "LINKS_TO", kind: "link", origin: "body", sections: [] } as S["EdgeRow"];
    const [plain, near] = [undefined, [edge]].map((e) => layoutTerritory(topicTerritory(tea, clusters, map, bridges.rows, e)));
    const places = (l: typeof plain) => l.dots.map((d) => `${d.x},${d.y}`).sort();
    expect(places(near)).toEqual(places(plain));
    expect({ ...near, dots: [] }).toEqual({ ...plain, dots: [] });
    const far = (l: typeof plain) => Math.hypot(l.dots[0].x - l.dots[5].x, l.dots[0].y - l.dots[5].y);
    expect(far(near)).toBeLessThanOrEqual(far(plain));
  });

  it("is one undivided continent for a topic with no subtopics and no links", () => {
    const d = data(alone);
    expect(d.provinces.map((p) => p.name)).toEqual([null]);
    expect([d.continents.length, d.dots.length, d.lines.length]).toEqual([1, 2, 0]);
  });
});

const PAGE = "/understand/topic-clusters";
const open = (t: S["Topic"], more: Record<string, unknown> = {}, query = "") =>
  renderApp(`${PAGE}?topic=${encodeURIComponent(t.key)}${query}`, {
    "/knowledge/topic-clusters": clusters, "/knowledge/topic-map": map, "/knowledge/bridge-notes": bridges,
    "/knowledge/topic-map/edge": { edge: map.edges[0], pairs: [], top_notes: [], subtopic_pairs: [] }, ...more,
  });
const drawn = () => screen.findByRole("group", { name: /^Map of the/ });
const rows = () => within(screen.getByRole("table", { name: "Notes in this topic" })).getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell")[0].textContent);
const where = () => screen.getByTestId("where").textContent!;
const panel = () => screen.queryByRole("complementary", { name: "Sky ↔ Tea" });

describe("the map on a topic's page", () => {
  it("draws the topic and those it is linked to, with a legend", async () => {
    open(tea);
    const m = within(await drawn());
    expect(screen.getByRole("group", { name: "Map of the 5 notes in this topic and 2 linked topics" })).toBeInTheDocument();
    expect(m.getByRole("button", { name: "Topic Tea, 5 notes" })).toBeInTheDocument();
    expect(m.getByRole("button", { name: "Topic Sky, 2 linked notes" })).toBeInTheDocument();
    expect(m.getByRole("link", { name: "Cloud" })).toHaveAttribute("href", `/note?path=${encodeURIComponent(path("Cloud"))}`);
    expect(screen.getByRole("list", { name: "Legend" })).toHaveTextContent("TopicSubtopicEvergreen11030+Links in this topicLinked note pairs");
    expect(screen.queryByRole("heading", { name: "Linked topics" })).toBeNull();
  });

  it("narrows the notes to a subtopic, and shows them all again", async () => {
    open(tea);
    const m = within(await drawn());
    const serving = m.getByRole("button", { name: "Subtopic Serving, 2 notes" });
    await userEvent.click(serving);
    expect(rows()).toEqual(["Water", "Cup"]);
    expect(serving).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("note", { name: "Why this subtopic has its name" })).toHaveTextContent("Subtopic “Serving” is named after Water");
    await userEvent.click(serving);
    expect(rows()).toHaveLength(3); // the groups
    expect(screen.getByRole("note", { name: "Why this topic has its name" })).toHaveTextContent("Named after Leaf");
    await userEvent.click(m.getByRole("button", { name: "Subtopic In no subtopic, 1 note" }));
    expect(rows()).toEqual(["Steam"]);
    await userEvent.click(screen.getByRole("button", { name: "Show all the topic's notes" }));
    expect(rows()).toHaveLength(3);
    await userEvent.click(serving);
    await userEvent.click(m.getByRole("button", { name: "Topic Tea, 5 notes" }));
    expect(rows()).toHaveLength(3);
  });

  it("opens a linked topic from its name, or a subtopic's, with nothing narrowed", async () => {
    open(tea);
    await userEvent.click(within(await drawn()).getByRole("button", { name: "Subtopic Serving, 2 notes" }));
    await userEvent.click(screen.getByRole("button", { name: "Subtopic Night, 1 linked note" }));
    expect(screen.getByRole("heading", { name: "Sky" })).toBeInTheDocument();
    expect(where()).toBe(`${PAGE}?topic=Evergreen%2FStar.md`);
    expect(rows()).toEqual(["Night2 notes", "Day2 notes"]);
    await userEvent.click(screen.getByRole("button", { name: "Topic Clay, 1 linked note" }));
    expect(screen.getByRole("heading", { name: "Clay" })).toBeInTheDocument();
  });

  it("opens a line's note pairs, and closes them with Esc or the same number", async () => {
    open(tea);
    await drawn();
    const line = screen.getByRole("button", { name: "Sky ↔ Tea · 3 pairs" });
    await userEvent.click(line);
    expect(panel()).toBeInTheDocument();
    expect(where()).toContain("edge_a=Evergreen%2FStar.md&edge_b=Evergreen%2FLeaf.md");
    await userEvent.keyboard("{Escape}{Escape}"); // the first hides the selected note's links
    expect(panel()).toBeNull();
    expect(where()).toBe(`${PAGE}?topic=Evergreen%2FLeaf.md`);
    await userEvent.click(line);
    await userEvent.click(line);
    expect(panel()).toBeNull();
  });

  it("opens a line from the URL, but not one between two other topics", async () => {
    const at = (a: string, b: string) => `&edge_a=${encodeURIComponent(path(a))}&edge_b=${encodeURIComponent(path(b))}`;
    const { unmount } = open(tea, {}, at("Moon", "Cup"));
    await drawn();
    expect(panel()).toBeInTheDocument();
    unmount();
    open(tea, {}, at("Moon", "Kiln"));
    await drawn();
    expect(screen.queryByRole("complementary", { name: /↔/ })).toBeNull();
  });

  it("tells about a linked topic while its name is hovered", async () => {
    open(tea);
    await drawn();
    fireEvent.mouseEnter(screen.getByRole("button", { name: "Topic Sky, 2 linked notes" }));
    expect(screen.getByRole("tooltip")).toHaveTextContent("SkyTopicNotes4: 4 EvergreenLinks4 inside, 3 to other topicsSubtopicsNight (2), Day (2)2 notes linked with Tea.Click to open this topic.");
  });

  it("says when the topic has no links to others", async () => {
    open(alone);
    await drawn();
    expect(screen.getByText("This topic has no links to other topics.")).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Legend" })).toHaveTextContent(/^TopicEvergreen11030\+Links in this topic$/);
  });

  it("keeps the notes when the map can't be loaded", async () => {
    open(tea, { "/knowledge/bridge-notes": () => new Response("{}", { status: 500 }) });
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn’t load the map");
    expect(rows()).toHaveLength(3);
  });
});

describe("the links around a note on the map", () => {
  // Leaf, the topic's own note, is linked with Pot and Star; Pot with Water and, twice, Cup; Cup with Water.
  const link = (a: string, b: string, type = "LINKS_TO"): S["EdgeRow"] => ({ source: path(a), target: path(b), type, kind: "link", origin: "body", sections: [] });
  const edges = [link("Leaf", "Pot"), link("Star", "Leaf"), link("Pot", "Water"), link("Pot", "Cup"), link("Cup", "Pot", "SUPPORT"), link("Cup", "Water"), link("Cup", "Not on the map")];
  const start = async (more: Record<string, unknown> = {}, query = "") => {
    const view = open(tea, { "/edges/all": edges, "/notes/all": [{ ...note("Pot"), words: 99 }], ...more }, query);
    const m = within(await drawn());
    await vi.waitFor(() => expect(view.container.querySelector(".territory-note-link")).not.toBeNull());
    const lines = () => [1, 2, 3].map((n) => view.container.querySelectorAll(`.territory-note-link.is-layer-${n}`).length);
    const faint = () => [...view.container.querySelectorAll(".territory-dot.is-faint")].map((d) => d.getAttribute("aria-label"));
    const shown = () => within(screen.getByRole("status", { name: "Note whose links are shown" })).queryByRole("link")?.textContent;
    const places = () => [...view.container.querySelectorAll<HTMLElement>(".territory-dot")].map((d) => [d.style.left, d.style.top]);
    return { m, lines, faint, shown, places, container: view.container, dot: (name: string) => m.getByRole("link", { name }) };
  };
  const hops = (n: number) => userEvent.click(within(screen.getByRole("group", { name: "Hops" })).getByRole("button", { name: String(n) }));

  it("starts with the note the topic is named after, one hop away", async () => {
    const { lines, faint, shown, dot } = await start();
    expect([shown(), lines()]).toEqual(["Leaf", [2, 0, 0]]);
    expect(dot("Leaf")).toHaveAttribute("aria-current", "true");
    expect(faint()).toEqual(["Water", "Cup", "Steam", "Cloud", "Kiln"]);
  });

  it("selects a note with a click or Enter, without leaving, and clears it to the plain map", async () => {
    const { lines, faint, shown, dot, container } = await start();
    const before = where();
    const back = async (go: () => Promise<unknown>) => {
      await userEvent.click(dot("Pot"));
      expect([shown(), lines()]).toEqual(["Pot", [3, 0, 0]]); // the pair joined twice has one line
      await go();
      expect([shown(), lines(), faint()]).toEqual([undefined, [0, 0, 0], []]);
    };
    await back(() => userEvent.click(dot("Pot")));
    await back(() => userEvent.keyboard("{Escape}"));
    await back(() => userEvent.click(container.querySelector(".territory-coast")!));
    await back(() => userEvent.click(screen.getByRole("button", { name: "Hide the links" })));
    dot("Cup").focus();
    await userEvent.keyboard("{Enter}");
    expect(shown()).toBe("Cup");
    await userEvent.click(dot("Leaf"));
    await userEvent.click(dot("Leaf"));
    expect(shown()).toBeUndefined(); // the topic's own note too
    await hops(2);
    expect([shown(), lines()]).toEqual(["Leaf", [2, 2, 0]]);
    expect(where()).toBe(before);
  });

  it("opens the note with Shift+click or Shift+Enter, and leaves a new tab to the browser", async () => {
    const { shown, dot } = await start();
    const plain = createEvent.click(dot("Pot"), { metaKey: true });
    dot("Pot").addEventListener("click", (e) => { expect(e.defaultPrevented).toBe(false); });
    fireEvent(dot("Pot"), plain);
    expect(plain.defaultPrevented).toBe(false);
    expect(shown()).toBe("Leaf");
    const user = userEvent.setup();
    await user.keyboard("{Shift>}");
    await user.click(dot("Pot"));
    expect(where()).toBe(`/note?path=${encodeURIComponent(path("Pot"))}`);
  });

  it("keeps the hops while the selection moves, and moves no dot", async () => {
    const { lines, faint, dot, places } = await start();
    const before = places();
    await hops(2);
    expect(lines()).toEqual([2, 2, 0]); // not Cup - Water, both two hops away
    expect(faint()).toEqual(["Steam", "Cloud", "Kiln"]);
    await userEvent.click(dot("Star"));
    expect(lines()).toEqual([1, 1, 0]);
    await hops(3);
    expect(lines()).toEqual([1, 1, 2]);
    await userEvent.keyboard("{Escape}");
    expect(lines()).toEqual([0, 0, 0]);
    expect(within(screen.getByRole("group", { name: "Hops" })).getByRole("button", { name: "3" })).toHaveAttribute("aria-pressed", "true");
    expect(places()).toEqual(before);
  });

  it("draws a link straight inside a subtopic, and curved to another", async () => {
    const { container } = await start();
    const shapes = [...container.querySelectorAll(".territory-note-link")].map((l) => l.getAttribute("d")!.replace(/[^A-Z]/g, ""));
    expect(shapes.sort()).toEqual(["ML", "MQ"]); // Leaf - Pot, Leaf - Star
  });

  it("shows both notes of a hovered link, and does nothing on a click on it", async () => {
    const { container, shown } = await start();
    const tips = () => [...container.querySelectorAll(".territory-tip")].map((t) => t.textContent).sort();
    const link = [...container.querySelectorAll(".territory-note-hit")].find((l) => l.getAttribute("d")!.includes("Q"))!; // Leaf - Star
    await userEvent.hover(link);
    expect(tips()).toEqual(["Leaf", "Star"]);
    expect([...container.querySelectorAll(".territory-dot.is-linked")].map((d) => d.getAttribute("aria-label")).sort()).toEqual(["Leaf", "Star"]);
    expect(container.querySelector(".territory-note-link.is-hovered")).toHaveAttribute("d", link.getAttribute("d"));
    await userEvent.click(link);
    expect(shown()).toBe("Leaf");
    await userEvent.unhover(link);
    expect(tips()).toEqual([]);
    expect(container.querySelectorAll(".is-linked, .is-hovered, .is-hovering")).toHaveLength(0);
  });

  it("keeps a picked subtopic's notes bright", async () => {
    const { m, faint } = await start();
    await userEvent.click(m.getByRole("button", { name: "Subtopic Serving, 2 notes" }));
    expect(faint()).toEqual(["Steam", "Cloud", "Kiln"]);
  });

  it("closes the panel with a second Esc", async () => {
    const { shown, dot } = await start({}, `&edge_a=${encodeURIComponent(path("Moon"))}&edge_b=${encodeURIComponent(path("Cup"))}`);
    await userEvent.click(dot("Pot"));
    await userEvent.keyboard("{Escape}");
    expect([shown(), !!panel()]).toEqual([undefined, true]);
    await userEvent.keyboard("{Escape}");
    expect(panel()).toBeNull();
  });

  it("sizes the topic's dots by their links, and says what a note is", async () => {
    const { container, dot } = await start({
      "/knowledge/topic-clusters": { ...clusters, topics: [{ ...tea, notes: tea.notes.map((n) => (n.title === "Pot" ? { ...n, links: 30 } : n)) }, sky, clay, alone] },
    });
    expect(dot("Pot").style.width).toBe("28px");
    expect(dot("Leaf").style.width).toBe("22px"); // the least click area
    expect(dot("Star").style.width).toBe(""); // a linked topic's
    fireEvent.mouseEnter(dot("Pot"));
    expect(container.querySelector(".territory-tip")).toHaveTextContent("Pot · 30 links in this topic · 99 words");
    fireEvent.mouseEnter(dot("Star"));
    expect(container.querySelector(".territory-tip")).toHaveTextContent(/^Star$/);
  });

  it("keeps the map, with nothing faded, when the links can't be loaded", async () => {
    const { container } = open(tea, { "/edges/all": () => new Response("{}", { status: 500 }) });
    await drawn();
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn’t load the links between the notes.");
    expect(container.querySelectorAll(".is-faint, .territory-note-link")).toHaveLength(0);
  });
});
