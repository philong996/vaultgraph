import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { S } from "../api/client";
import {
  clampZoom, scaled,
  clutter, colourStep, layoutTopics, lineWidth, middle, orderTopics, packSubtopics, putInside, radius,
} from "../pages/understand/topicMap/topicMapLayout";
import { forgetPlaces } from "../pages/understand/topicMap/usePlaces";
import { renderApp } from "./helpers";

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
  forgetPlaces();
});

const path = (title: string) => `Evergreen/${title}.md`;
const topic = (label: string, size: number, more: Partial<S["MapTopic"]> = {}): S["MapTopic"] => ({
  key: path(label), label, label_type: "Evergreen", size, by_label: { Evergreen: size - 1, Literature: 1 },
  links_inside: size, links_outside: 1, subtopics: [], ...more,
});
const edge = (a: string, b: string, pairs: number, more: Partial<S["TopicEdge"]> = {}): S["TopicEdge"] => ({
  a: path(a), b: path(b), pairs, relationships: pairs, by_kind: { relation: 0, frontmatter: 0, link: pairs }, normalized: pairs / 100, ...more,
});

const map: S["TopicMap"] = {
  topics: [
    topic("Tham ái", 40, { subtopics: [{ key: path("Tham ái"), label: "Nghiệp", label_type: "Evergreen", size: 20, by_label: { Evergreen: 20 }, links_inside: 25 }, { key: path("Tâm"), label: "Tâm", label_type: "Reference", size: 12, by_label: { Reference: 2, Evergreen: 9, Literature: 1 }, links_inside: 14 }] }),
    topic("Spark", 25), topic("Bát Chánh Đạo", 16), topic("Delta", 9), topic("Alone", 6, { links_outside: 0 }),
  ],
  edges: [
    edge("Bát Chánh Đạo", "Tham ái", 12, { relationships: 14, by_kind: { relation: 1, frontmatter: 0, link: 13 } }),
    edge("Delta", "Spark", 4),
    edge("Spark", "Tham ái", 1),
  ],
  summary: { topics: 5, linked_pairs: 3, possible_pairs: 10, standing_alone: 1 },
  error: null,
};

const clusters: S["TopicClusters"] = {
  topics: map.topics.map((t) => ({
    ...t, no_subtopic: 0, subtopics: [],
    notes: [t.label, `${t.label} note`].map((title) => ({ path: path(title), title, label: "Evergreen", subtype: "concept", links: 1 })),
  })),
  in_topics: 96, in_small_groups: 3, small_groups: 1, no_links: 7, error: null,
};

const ref = (title: string) => ({ path: path(title), title, label: "Evergreen", subtype: "concept" });
const pairs = (typed: number, links: number): S["TopicPair"][] => [
  ...Array.from({ length: typed }, (_, i) => ({ source: ref(`T${i}`), target: ref("Tham ái"), kind: "relation" as const, relations: ["support"], both_ways: false })),
  ...Array.from({ length: links }, (_, i) => ({ source: ref(`L${i}`), target: ref("Tham ái"), kind: "link" as const, relations: [], both_ways: false })),
];
const detail: S["TopicEdgeDetail"] = {
  edge: map.edges[0], pairs: pairs(1, 11), top_notes: [{ ...ref("Tập Đế"), count: 5 }],
  subtopic_pairs: [{ a: { key: null, label: "Bát Chánh Đạo" }, b: { key: path("Tâm"), label: "Tâm" }, count: 8 }],
};

const PAGE = "/understand/topic-clusters";
const SELECTED = `edge_a=${encodeURIComponent(path("Bát Chánh Đạo note"))}&edge_b=${encodeURIComponent(path("Tham ái"))}`;
const open = (query = "", more = {}) =>
  renderApp(`${PAGE}${query ? `?${query}` : ""}`, {
    "/knowledge/topic-clusters": clusters, "/knowledge/topic-map": map, "/knowledge/topic-map/edge": detail, ...more,
  });
const strongest = () => screen.findByRole("button", { name: "Bát Chánh Đạo ↔ Tham ái · 12 pairs · 1 typed" });
const panel = () => screen.queryByRole("complementary", { name: "Bát Chánh Đạo ↔ Tham ái" });
const edges = () => screen.getAllByRole("button", { name: / ↔ / });
const info = () => document.querySelector(".map-info");
const counts = () => [...document.querySelectorAll(".map-legend-count")].map((c) => c.textContent);
const largest = () => document.querySelector(".map-subtopics");
const where = () => screen.getByTestId("where").textContent!;

describe("Topic map", () => {
  it("draws the linked topics above the table, and lists the others", async () => {
    open();
    await strongest();
    expect(screen.getByText(/5 topics ·/, { selector: "p.muted:not([role])" })).toHaveTextContent(
      "5 topics · 3 topic pairs linked · 7 of 10 possible pairs have no link · 1 topic stands alone",
    );
    const drawn = within(screen.getByRole("group", { name: /^Map of 4 linked topics and 3 links/ }));
    expect(drawn.getAllByRole("button", { name: / notes · / })).toHaveLength(4);
    expect(within(screen.getByRole("region", { name: /^Standing alone/ })).getByRole("link", { name: "Alone" })).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Topics" })).toBeInTheDocument();
  });

  it("counts each topic's subtopics and linked topics in the table", async () => {
    const split = { ...clusters, topics: clusters.topics.map((t, i) => (i ? t : { ...t, subtopics: [clusters.topics[1], clusters.topics[2]] })) };
    open("", { "/knowledge/topic-clusters": split });
    await strongest();
    const table = within(screen.getByRole("table", { name: "Topics" }));
    const at = (label: string) => table.getAllByRole("columnheader").findIndex((h) => h.textContent!.startsWith(label));
    const column = (label: string) => table.getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell")[at(label)].textContent);
    expect(column("Subtopics")).toEqual(["2", "0", "0", "0", "0"]);
    expect(column("Linked topics")).toEqual(["2", "2", "1", "1", "0"]);
  });

  it("opens the panel for an edge, with its counts by kind, and closes it with Esc, ✕", async () => {
    const { container } = open();
    await userEvent.click(await strongest());
    const p = within(panel()!);
    expect(panel()).toHaveTextContent("1 typed · 0 frontmatter · 13 links");
    expect(panel()).toHaveTextContent("3× stronger than the next edge (4 pairs)");
    expect(await p.findByText("Bát Chánh Đạo ↔ Tâm")).toBeInTheDocument();
    expect(p.getByRole("link", { name: "Tập Đế" })).toBeInTheDocument();
    expect(container.querySelector(".map-subtopic.main")).toHaveAttribute("data-subtopic", "Tâm");
    expect(where()).toContain("edge_a=");
    await userEvent.keyboard("{Escape}");
    expect(panel()).toBeNull();
    expect(where()).toBe(PAGE);
    await userEvent.click(await strongest());
    await userEvent.click(screen.getByRole("button", { name: "Close topic edge panel" }));
    expect(panel()).toBeNull();
    expect(await strongest()).toHaveFocus();
  });

  it("says what is under the pointer in a line below the map", async () => {
    const { container } = open(SELECTED);
    await strongest();
    await screen.findByRole("table", { name: "Note pairs" });
    expect(info()).toBeEmptyDOMElement();
    expect(container.querySelector(".map-canvas")).not.toContainElement(info() as HTMLElement);
    const topicText = "Tham ái · 40 notes · 40 links inside · 1 outside";
    await userEvent.hover(screen.getByRole("button", { name: `${topicText} · 39 Evergreen, 1 Literature · Largest subtopics: Nghiệp 20, Tâm 12` }));
    expect(info()).toHaveTextContent(topicText);
    expect(counts()).toEqual(["39", "1", "0", "0"]);
    expect(largest()).toHaveTextContent("Largest subtopicsNghiệp 20Tâm 12");
    expect(largest()!.compareDocumentPosition(info()!)).toBe(Node.DOCUMENT_POSITION_FOLLOWING); // above the details
    const sub = container.querySelector(".map-subtopic.main")!;
    await userEvent.hover(sub);
    expect(info()).toHaveTextContent("Subtopic · Tâm · 12 notes · 14 links inside · carries most of this edge");
    expect(counts()).toEqual(["9", "1", "2", "0"]);
    expect(largest()).toHaveTextContent("Nghiệp 20"); // still its topic's
    expect(container.querySelector(".map-canvas")).not.toContainElement(info() as HTMLElement);
    await userEvent.unhover(sub);
    expect(info()).not.toHaveTextContent("Subtopic");
    await userEvent.hover(await strongest());
    expect(info()).toHaveTextContent("12 pairs · 1 typed");
    expect(counts()).toEqual(["", "", "", ""]);
    expect(largest()).toBeEmptyDOMElement();
    await userEvent.unhover(await strongest());
    expect(info()).toBeEmptyDOMElement();
  });

  it("shows the subtopics of every split topic, until turned off", async () => {
    const two = { ...map, topics: map.topics.map((t) => (t.label === "Spark" ? { ...t, subtopics: map.topics[0].subtopics } : t)) };
    const { container, fetchMock } = open("", { "/knowledge/topic-map": two });
    await strongest();
    expect(container.querySelectorAll(".map-subtopic")).toHaveLength(4);
    expect(container.querySelectorAll(".map-subtopic.main")).toHaveLength(0); // only on a selected edge
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes("topic-map/edge"))).toBe(false);
    await userEvent.click(screen.getByRole("checkbox", { name: "Subtopics" }));
    expect(container.querySelectorAll(".map-subtopic")).toHaveLength(0);
    expect(where()).toBe(`${PAGE}?sub=0`);
  });

  it("works by keyboard", async () => {
    open();
    (await strongest()).focus();
    await waitFor(() => expect(info()).toHaveTextContent("Bát Chánh Đạo ↔ Tham ái · 12 pairs · 1 typed"));
    await userEvent.keyboard("{Enter}");
    expect(panel()).toBeInTheDocument();
  });

  it("shows 7 pairs, then all of them, and never hides a typed one", async () => {
    open(SELECTED);
    const rows = () => within(screen.getByRole("table", { name: "Note pairs" })).getAllByRole("row").length - 1;
    await userEvent.click(await screen.findByRole("button", { name: "Show all 12 pairs →" }));
    expect(rows()).toBe(12);
  });

  it("shows every typed pair past the first 7", async () => {
    open(SELECTED, { "/knowledge/topic-map/edge": { ...detail, pairs: pairs(9, 3) } });
    expect(await screen.findByRole("button", { name: "Show all 12 pairs →" })).toBeInTheDocument();
    expect(within(screen.getByRole("table", { name: "Note pairs" })).getAllByRole("row")).toHaveLength(10);
  });

  it("asks whether two topics are one only from 10 pairs", async () => {
    const weak = { ...map, edges: [edge("Bát Chánh Đạo", "Tham ái", 9), edge("Delta", "Spark", 1)] };
    open(SELECTED, { "/knowledge/topic-map": weak });
    expect(await screen.findByRole("complementary")).toBeInTheDocument();
    expect(screen.queryByText(/may be one topic/)).toBeNull();
  });

  it("hides edges below Min pairs, and a selected one with them", async () => {
    open(SELECTED);
    await strongest();
    expect(panel()).toBeInTheDocument();
    const range = screen.getByRole("slider", { name: /Min pairs/ });
    fireEvent.change(range, { target: { value: "4" } });
    expect(edges()).toHaveLength(2);
    expect(panel()).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^Delta ↔ Spark/ }));
    fireEvent.change(range, { target: { value: "5" } });
    expect(screen.queryByRole("complementary")).toBeNull();
    expect(where()).toBe(`${PAGE}?min=5`);
  });

  it("highlights the whole row and column of a cell, or the one whose name is pointed at", async () => {
    const { container } = open("view=matrix");
    const cell = (await screen.findAllByRole("button", { name: /^Bát Chánh Đạo ↔ Tham ái/ }))[0];
    const marked = () => ["row", "col"].map((c) => container.querySelectorAll(`.topic-matrix .over-${c}`).length);
    expect(marked()).toEqual([0, 0]);
    await userEvent.hover(cell);
    expect(marked()).toEqual([6, 6]); // 5 cells and the name
    expect(cell.closest("td")).toHaveClass("over-row", "over-col");
    await userEvent.hover(container.querySelector("tbody th")!);
    expect(marked()).toEqual([6, 0]);
    await userEvent.hover(container.querySelectorAll("thead th")[1]);
    expect(marked()).toEqual([0, 6]);
    await userEvent.unhover(container.querySelector(".topic-matrix")!);
    expect(marked()).toEqual([0, 0]);
    fireEvent.focus(cell);
    expect(marked()).toEqual([6, 6]);
  });

  it("keeps the selection in the matrix, whatever Min pairs is", async () => {
    open(SELECTED);
    await strongest();
    await userEvent.click(screen.getByRole("button", { name: "Matrix" }));
    expect(panel()).toHaveTextContent("normalized0.12");
    expect(edges()).toHaveLength(6); // each edge in two cells
    await userEvent.click(screen.getByRole("button", { name: "Map" }));
    expect(panel()).toBeInTheDocument();
  });

  it("opens a full address", async () => {
    open(`view=matrix&weight=normalized&order=az&hide=1&${SELECTED}`);
    const table = await screen.findByRole("table", { name: /^Links between topics/ });
    expect(within(table).getAllByRole("rowheader").map((h) => h.textContent)).toEqual(["Bát Chánh Đạo 16", "Delta 9", "Spark 25", "Tham ái 40"]);
    expect(within(table).getAllByRole("button")[0]).toHaveTextContent("0.12");
    expect(panel()).toBeInTheDocument();
  });

  it("keeps the table when the map fails, and tries again", async () => {
    let calls = 0;
    open("", { "/knowledge/topic-map": () => new Response(JSON.stringify(calls++ ? map : { detail: "down" }), { status: calls > 1 ? 200 : 503 }) });
    expect(await screen.findByText(/Couldn’t load the topic map: down/)).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Topics" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await strongest()).toBeInTheDocument();
  });

  it("says when no topics are linked", async () => {
    open("", { "/knowledge/topic-map": { ...map, edges: [], summary: { ...map.summary, linked_pairs: 0, standing_alone: 5 } } });
    expect(await screen.findByText("No topics are linked yet")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: /^Standing alone/ })).getAllByRole("listitem")).toHaveLength(5);
  });

  it("ignores an address whose topics aren't linked", async () => {
    open(`edge_a=${encodeURIComponent(path("Alone"))}&edge_b=${encodeURIComponent(path("Spark"))}`);
    await strongest();
    await waitFor(() => expect(screen.queryByRole("complementary")).toBeNull());
  });
});

describe("the topic edge panel's width", () => {
  const line = () => screen.getByRole("separator", { name: "Width of the topic edge panel" });
  const width = () => Number(line().getAttribute("aria-valuenow"));

  it("has a line to resize it only while it is open, in both views", async () => {
    open();
    await strongest();
    expect(screen.queryByRole("separator")).toBeNull();
    await userEvent.click(await strongest());
    expect(panel()).toHaveTextContent(/^Topic edge/);
    expect(width()).toBe(520);
    await userEvent.click(screen.getByRole("button", { name: "Matrix" }));
    expect(panel()).toHaveTextContent(/^Topic edge/);
    expect(line()).toBeInTheDocument();
  });

  it("follows a drag and the arrow keys, no narrower than 320, and is remembered", async () => {
    const { unmount } = open(SELECTED);
    await strongest();
    const drag = (to: number) => {
      fireEvent.pointerDown(line(), { button: 0, clientX: 800 });
      fireEvent.pointerMove(window, { clientX: to });
      fireEvent.pointerUp(window);
      fireEvent.pointerMove(window, { clientX: 0 }); // after the release
    };
    drag(700);
    expect(width()).toBe(620);
    await userEvent.keyboard("{ArrowRight}");
    expect(width()).toBe(600);
    unmount();
    open(SELECTED);
    await strongest();
    expect(width()).toBe(600);
    drag(1500);
    expect(width()).toBe(320);
    await userEvent.dblClick(line());
    expect(width()).toBe(520);
  });
});

describe("on a topic's page", () => {
  const PAGE_OF = (label: string) => `topic=${encodeURIComponent(path(label))}`;
  const circles = () => screen.getAllByRole("button", { name: / notes · / }).map((c) => c.getAttribute("aria-label")!.split(" · ")[0]);

  it("maps the topic with those it is linked to, without the settings of the whole map", async () => {
    open(`${PAGE_OF("Tham ái")}&min=9&view=matrix&weight=normalized`);
    await strongest();
    expect(circles()).toEqual(["Tham ái", "Spark", "Bát Chánh Đạo"]);
    expect(edges()).toHaveLength(2);
    expect([...document.querySelectorAll(".map-pill-text")].map((t) => t.textContent)).toEqual(["12", "1"]);
    expect(info()).toHaveTextContent("Tham ái · 40 notes");
    expect(screen.queryByRole("button", { name: "← All topics" })).toBeNull();
    expect(screen.queryByRole("group", { name: "Topic map settings" })).toBeNull();
    expect(screen.queryByRole("region", { name: /^Standing alone/ })).toBeNull();
    expect(screen.getByRole("table", { name: "Notes in this topic" })).toBeInTheDocument();
  });

  it("opens a line's note pairs, and stays on the page after Esc", async () => {
    open(PAGE_OF("Tham ái"));
    await userEvent.click(await strongest());
    expect(panel()).toHaveTextContent("3× stronger than the next edge (4 pairs)"); // of the whole map
    await userEvent.keyboard("{Escape}");
    expect(panel()).toBeNull();
    await userEvent.keyboard("{Escape}");
    expect(where()).toBe(`${PAGE}?topic=${encodeURIComponent(path("Tham ái")).replace("%20", "+")}`);
  });

  it("opens the page of a linked topic on a click", async () => {
    open(PAGE_OF("Tham ái"));
    await strongest();
    await userEvent.click(screen.getByRole("button", { name: /^Spark · 25 notes/ }));
    expect(screen.getByRole("heading", { name: "Spark" })).toBeInTheDocument();
    expect(circles()).toEqual(["Tham ái", "Spark", "Delta"]);
  });

  it("says when the topic has no links to others", async () => {
    open(PAGE_OF("Alone"));
    expect(await screen.findByText("This topic has no links to other topics.")).toBeInTheDocument();
    expect(document.querySelector(".map-frame")).toBeNull();
  });
});

describe("focus on one topic", () => {
  const circles = () => screen.getAllByRole("button", { name: / notes · / }).map((c) => c.getAttribute("aria-label")!.split(" · ")[0]);
  const circle = (name: string) => screen.getByRole("button", { name: new RegExp(`^${name} · \\d+ notes`) });
  // The name of the topic in focus.
  const focused = () => document.querySelector('.map-topic[aria-pressed="true"]')?.getAttribute("aria-label")?.split(" · ")[0];
  const labels = () => [...document.querySelectorAll(".map-pill-text")].map((t) => t.textContent);

  it("shows only the topic's own edges with their weights, and goes back", async () => {
    // Tham ái and Delta are both linked to Spark, and here to each other too.
    const more = { ...map, edges: [...map.edges, edge("Delta", "Tham ái", 2)] };
    open("", { "/knowledge/topic-map": more });
    await strongest();
    await userEvent.click(circle("Spark"));
    expect(circles()).toEqual(["Tham ái", "Spark", "Delta"]);
    expect(edges().map((e) => e.getAttribute("aria-label"))).toEqual(["Delta ↔ Spark · 4 pairs", "Spark ↔ Tham ái · 1 pair"]);
    expect(labels()).toEqual(["4", "1"]);
    expect(focused()).toBe("Spark");
    expect(where()).toBe(`${PAGE}?focus=Evergreen%2FSpark.md`);
    await userEvent.click(screen.getByRole("button", { name: "← All topics" }));
    expect(circles()).toHaveLength(4);
    expect(circle("Spark")).toHaveFocus();
    expect(focused()).toBeUndefined();
    expect(labels()).toEqual([]);
    expect(where()).toBe(PAGE);
  });

  it("describes the topic in focus when nothing is pointed at", async () => {
    open(`focus=${encodeURIComponent(path("Spark"))}`);
    await waitFor(() => expect(focused()).toBe("Spark"));
    expect(info()).toHaveTextContent("Spark · 25 notes");
    await userEvent.hover(circle("Delta"));
    expect(info()).toHaveTextContent("Delta · 9 notes");
    await userEvent.unhover(circle("Delta"));
    expect(info()).toHaveTextContent("Spark · 25 notes");
  });

  it("moves to a neighbour on a click, and opens the topic with Shift", async () => {
    open(`focus=${encodeURIComponent(path("Spark note"))}`);
    await waitFor(() => expect(focused()).toBe("Spark"));
    await userEvent.click(circle("Delta"));
    expect(focused()).toBe("Delta");
    fireEvent.click(circle("Delta"), { shiftKey: true });
    expect(where()).toBe(`${PAGE}?topic=Evergreen%2FDelta.md`);
  });

  it("works by keyboard: Enter focuses, Shift and Enter opens", async () => {
    open();
    await strongest();
    fireEvent.keyDown(circle("Spark"), { key: "Enter" });
    expect(focused()).toBe("Spark");
    fireEvent.keyDown(circle("Spark"), { key: "Enter", shiftKey: true });
    expect(where()).toBe(`${PAGE}?topic=Evergreen%2FSpark.md`);
  });

  it("keeps the panel of an edge that still shows, and Esc closes it before leaving the focus", async () => {
    open(SELECTED);
    await strongest();
    await userEvent.click(circle("Tham ái"));
    expect(panel()).toBeInTheDocument();
    expect(labels()).toEqual(["12 pairs", "1"]);
    await userEvent.keyboard("{Escape}");
    expect(panel()).toBeNull();
    expect(focused()).toBe("Tham ái");
    await userEvent.keyboard("{Escape}");
    expect(focused()).toBeUndefined();
    await userEvent.click(await strongest());
    await userEvent.click(circle("Spark"));
    expect(panel()).toBeNull();
    expect(where()).toBe(`${PAGE}?focus=Evergreen%2FSpark.md`);
  });

  it("follows Min pairs and the weight", async () => {
    open(`focus=${encodeURIComponent(path("Spark"))}&min=2&weight=normalized`);
    await waitFor(() => expect(focused()).toBe("Spark"));
    expect(labels()).toEqual(["0.04"]);
    expect(circles()).toEqual(["Spark", "Delta"]);
  });
});

describe("moving topics by hand", () => {
  const circle = (name: string) => screen.getByRole("button", { name: new RegExp(`^${name} · \\d+ notes`) });
  const at = (name: string) => circle(name).querySelector("g")!.getAttribute("transform")!.match(/-?[\d.]+/g)!.map(Number);
  const toCentre = (name: string) => [Math.sign(450 - at(name)[0]) * 40, Math.sign(330 - at(name)[1]) * 30];
  const drag = (name: string, dx: number, dy: number) => {
    const a = circle(name);
    fireEvent.pointerDown(a, { button: 0, clientX: 300, clientY: 300 });
    fireEvent.pointerMove(window, { clientX: 300 + dx, clientY: 300 + dy });
    fireEvent.pointerUp(window);
    fireEvent.click(a, { detail: 1 });
  };

  it("drags a circle with its lines, leaves the others, and doesn't open the topic", async () => {
    const { container } = open();
    await strongest();
    const [before, other, [dx, dy]] = [at("Delta"), at("Spark"), toCentre("Delta")];
    drag("Delta", dx, dy);
    expect(at("Delta")[0]).toBeCloseTo(before[0] + dx);
    expect(at("Delta")[1]).toBeCloseTo(before[1] + dy);
    expect(at("Spark")).toEqual(other);
    const line = container.querySelector(`[data-edge="${path("Delta")}~${path("Spark")}"] .map-line`)!;
    expect(Number(line.getAttribute("x1"))).toBeCloseTo(at("Delta")[0]);
    expect(where()).toBe(PAGE);
    await userEvent.click(screen.getByRole("button", { name: "Reset layout" }));
    expect(at("Delta")).toEqual(before);
    expect(screen.queryByRole("button", { name: "Reset layout" })).toBeNull();
  });

  it("has the whole frame to move in, also when zoomed out, and the map keeps what was moved out", async () => {
    const wide = vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(1200);
    open();
    await strongest();
    const svg = () => Number(screen.getByRole("group", { name: /^Map of/ }).getAttribute("width"));
    expect(svg()).toBe(1200);
    drag("Delta", 99999, 0);
    expect(at("Delta")[0]).toBeCloseTo(1200 - 18);
    for (let i = 0; i < 4; i++) await userEvent.click(screen.getByRole("button", { name: "Zoom out" }));
    expect(svg()).toBe(1200);
    const spark = at("Spark");
    drag("Delta", 99999, 99999);
    expect(at("Delta")).toEqual([1200 - 9, 660 - 9 - 20].map((v) => expect.closeTo(v, 0)));
    expect(at("Spark")).toEqual(spark);
    await userEvent.click(screen.getByRole("button", { name: /^Zoom 50%/ }));
    expect(svg()).toBe(2400);
    expect(at("Delta")[0]).toBeCloseTo(2400 - 18, 0);
    wide.mockRestore();
  });

  it("focuses on the topic on a press that barely moves", async () => {
    open();
    await strongest();
    drag("Delta", 2, 2);
    expect(where()).toBe(`${PAGE}?focus=Evergreen%2FDelta.md`);
  });

  it("follows the pointer when zoomed, and stays on the canvas", async () => {
    open();
    await strongest();
    await userEvent.click(screen.getByRole("button", { name: "Zoom in" }));
    const [before, [dx, dy]] = [at("Delta"), toCentre("Delta").map((d) => d / 2)];
    drag("Delta", dx, dy);
    expect(at("Delta")[0]).toBeCloseTo(before[0] + dx);
    drag("Delta", 99999, 99999);
    expect(at("Delta")[0]).toBeCloseTo((900 - 18) * 1.25);
    expect(at("Delta")[1]).toBeCloseTo((660 - 18) * 1.25 - 20);
  });

  it("moves the focused topic with Shift and the arrow keys", async () => {
    open();
    await strongest();
    const [before, [dx]] = [at("Delta"), toCentre("Delta")];
    circle("Delta").focus();
    fireEvent.keyDown(circle("Delta"), { key: dx > 0 ? "ArrowRight" : "ArrowLeft", shiftKey: true });
    expect(at("Delta")[0]).toBeCloseTo(before[0] + Math.sign(dx) * 20);
  });

  it("keeps the places through the matrix and a topic's page", async () => {
    open();
    await strongest();
    const [dx, dy] = toCentre("Delta");
    drag("Delta", dx, dy);
    const put = at("Delta");
    await userEvent.click(screen.getByRole("button", { name: "Matrix" }));
    await userEvent.click(screen.getByRole("button", { name: "Map" }));
    expect(at("Delta")).toEqual(put);
    fireEvent.click(circle("Spark"), { shiftKey: true });
    await userEvent.click(await screen.findByRole("link", { name: "All topics" }));
    await strongest();
    expect(at("Delta")).toEqual(put);
  });
});

describe("zoom", () => {
  const level = () => screen.getByRole("button", { name: /^Zoom \d+%/ }).textContent;
  const svg = () => screen.getByRole("group", { name: /^Map of/ });
  const width = () => Number(svg().getAttribute("width"));

  it("steps in and out with the buttons, within its limits, and goes back to 100%", async () => {
    open();
    await strongest();
    expect([level(), width()]).toEqual(["100%", 900]);
    await userEvent.click(screen.getByRole("button", { name: "Zoom in" }));
    expect([level(), width()]).toEqual(["125%", 1125]);
    for (let i = 0; i < 8; i++) await userEvent.click(screen.getByRole("button", { name: "Zoom in" }));
    expect(level()).toBe("400%");
    expect(screen.getByRole("button", { name: "Zoom in" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: /^Zoom 400%/ }));
    expect(level()).toBe("100%");
    for (let i = 0; i < 5; i++) await userEvent.click(screen.getByRole("button", { name: "Zoom out" }));
    expect(level()).toBe("50%");
  });

  it("grows the circles, not the lines", async () => {
    const { container } = open();
    await strongest();
    const r = () => Number(container.querySelector(".map-node")!.getAttribute("r"));
    const line = () => container.querySelector<SVGElement>(".map-edge")!.style.getPropertyValue("--w");
    const before = [r(), line()] as const;
    await userEvent.click(screen.getByRole("button", { name: "Zoom in" }));
    expect(r()).toBeCloseTo(before[0] * 1.25);
    expect(line()).toBe(before[1]);
  });

  it("has keys, and leaves the browser's own alone", async () => {
    open();
    (await strongest()).focus();
    await userEvent.keyboard("+");
    expect(level()).toBe("125%");
    await userEvent.keyboard("--");
    expect(level()).toBe("80%");
    await userEvent.keyboard("0");
    expect(level()).toBe("100%");
    await userEvent.keyboard("{Meta>}+{/Meta}");
    expect(level()).toBe("100%");
  });

  it("zooms with a pinch or a key and the wheel, not by scrolling", async () => {
    open();
    await strongest();
    expect(fireEvent.wheel(svg(), { deltaY: -20 })).toBe(true);
    expect(level()).toBe("100%");
    expect(fireEvent.wheel(svg(), { deltaY: -20, ctrlKey: true })).toBe(false); // the page doesn't zoom
    expect(level()).toBe("122%");
    fireEvent.wheel(svg(), { deltaY: -20, metaKey: true });
    expect(level()).toBe("149%");
  });

  it("moves the map by dragging, which keeps the selection; a click clears it", async () => {
    const { container } = open(SELECTED);
    await strongest();
    const box = container.querySelector(".map-scroll")!;
    box.scrollLeft = 100;
    const press = (to: number) => {
      fireEvent.pointerDown(svg(), { button: 0, clientX: 200, clientY: 100 });
      fireEvent.pointerMove(window, { clientX: to, clientY: 100 });
      fireEvent.pointerUp(window);
      fireEvent.click(svg());
    };
    press(150);
    expect(box.scrollLeft).toBe(150);
    expect(panel()).toBeInTheDocument();
    press(198);
    expect(box.scrollLeft).toBe(150);
    expect(panel()).toBeNull();
  });

  it("is kept while the matrix shows", async () => {
    open();
    await strongest();
    await userEvent.click(screen.getByRole("button", { name: "Zoom in" }));
    await userEvent.click(screen.getByRole("button", { name: "Matrix" }));
    expect(screen.queryByRole("group", { name: "Zoom" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Map" }));
    expect(level()).toBe("125%");
  });

  it("turns a place on the map into one on the canvas and back", () => {
    const layout = layoutTopics(map.topics, map.edges);
    for (const k of [0.5, 1, 4]) {
      const s = scaled(layout, k);
      const p = s.from(s.to({ x: 123, y: 45 }));
      expect(p.x).toBeCloseTo(123);
      expect(p.y).toBeCloseTo(45);
    }
    expect([clampZoom(0.1), clampZoom(1.004), clampZoom(9)]).toEqual([0.5, 1, 4]);
  });
});

describe("the map's geometry", () => {
  it("is the same every time, inside the canvas, without overlapping circles", () => {
    const layout = layoutTopics(map.topics, map.edges);
    expect(layoutTopics(map.topics, map.edges)).toEqual(layout);
    const placed = map.topics.filter((t) => layout.at.has(t.key)).map((t) => ({ ...layout.at.get(t.key)!, r: radius(t.size) }));
    expect(placed).toHaveLength(4);
    placed.forEach((p, i) => {
      expect(Math.min(p.x, p.y, layout.width - p.x, layout.height - p.y)).toBeGreaterThan(p.r);
      for (const q of placed.slice(i + 1)) expect(Math.hypot(p.x - q.x, p.y - q.y)).toBeGreaterThan(p.r + q.r);
    });
  });

  it("grows the canvas for more topics than fit", () => {
    const many = Array.from({ length: 30 }, (_, i) => topic(`T${i}`, 100));
    const layout = layoutTopics(many, many.slice(1).map((t) => ({ ...edge("x", "y", 1), a: many[0].key, b: t.key })));
    expect(layout.width).toBeGreaterThan(900);
  });

  it("counts a line behind a circle and two crossing lines as clutter", () => {
    const at = (x: number, y: number) => ({ key: `${x},${y}`, x, y, r: 5, half: 5 });
    const [a, b, c, d] = [at(0, 0), at(100, 100), at(0, 100), at(100, 0)];
    const link = (source: typeof a, target: typeof a) => ({ source, target, pairs: 1 });
    expect(clutter([a, b, c, d], [link(a, c), link(b, d)])).toBe(0);
    expect(clutter([a, b, c, d], [link(a, b), link(c, d)])).toBe(1);
    expect(clutter([a, b, at(50, 50)], [link(a, b)])).toBe(4);
  });

  it("grows the area only for a circle put outside it", () => {
    const layout = { width: 900, height: 660, at: new Map() };
    const frame = { width: 1200, height: 660 };
    expect(putInside(layout, 1, layout, frame, { x: 100, y: 100 }, 20)).toEqual({ at: { x: 100, y: 100 }, area: { width: 900, height: 660 } });
    expect(putInside(layout, 0.5, layout, frame, { x: -600, y: 330 }, 20)).toEqual({ at: { x: -600, y: 330 }, area: { width: 2140, height: 660 } });
  });

  it("packs subtopics inside the ring", () => {
    const circles = packSubtopics(map.topics[0].subtopics, 38);
    for (const c of circles) expect(Math.hypot(c.x, c.y) + c.r).toBeLessThan(32);
    expect(circles[0].r).toBeGreaterThan(circles[1].r);
  });

  it("puts an edge's middle between the circles, not the centres", () => {
    expect(middle({ x: 0, y: 0 }, 60, { x: 100, y: 0 }, 20)).toEqual({ x: 70, y: 0 });
  });
});

describe("scales and order", () => {
  it("steps the line width and the cell colour", () => {
    const of = (n: number) => edge("a", "b", n);
    expect([1, 2, 3, 4, 5, 19, 20].map((n) => lineWidth(of(n), "pairs", 0))).toEqual([1.25, 2, 2.5, 3, 3.5, 3.5, 10]);
    expect([1, 2, 3, 4, 19, 20].map((n) => colourStep(of(n), "pairs", 0))).toEqual([1, 2, 2, 3, 3, 4]);
    expect([5, 30, 75, 100].map((n) => lineWidth(of(n), "normalized", 1))).toEqual([1.25, 3, 10, 10]);
    expect([5, 10, 25, 75].map((n) => colourStep(of(n), "normalized", 1))).toEqual([1, 2, 3, 4]);
  });

  it("orders by neighbours without parting the strongest pair", () => {
    const labels = (order: "neighbours" | "size" | "az") => orderTopics(map.topics, map.edges, order).map((t) => t.label);
    expect(labels("neighbours")).toEqual(["Bát Chánh Đạo", "Tham ái", "Spark", "Delta", "Alone"]);
    expect(labels("size")).toEqual(["Tham ái", "Spark", "Bát Chánh Đạo", "Delta", "Alone"]);
    expect(labels("az")).toEqual(["Alone", "Bát Chánh Đạo", "Delta", "Spark", "Tham ái"]);
  });

  it("keeps a weakly linked topic near its only neighbour, not at the front", () => {
    // A chain of strong links, and Leaf with one weak link to B, whose sides are both taken.
    const names = ["A", "B", "C", "D", "E", "F"];
    const chain = names.slice(1).map((n, i) => edge(names[i], n, 5));
    const topics = [...names.map((n, i) => topic(n, 30 - i)), topic("Leaf", 5)];
    const order = orderTopics(topics, [...chain, edge("B", "Leaf", 1)], "neighbours").map((t) => t.label);
    expect(Math.abs(order.indexOf("Leaf") - order.indexOf("B"))).toBe(2); // just past A
    expect(["A,B,C,D,E,F", "F,E,D,C,B,A"]).toContain(order.filter((l) => l !== "Leaf").join());
  });

  it("orders by neighbours the same way every time, with the edges in any order", () => {
    const labels = (edges: S["TopicEdge"][]) => orderTopics(map.topics, edges, "neighbours").map((t) => t.label);
    expect(labels([...map.edges].reverse())).toEqual(labels(map.edges));
  });
});
