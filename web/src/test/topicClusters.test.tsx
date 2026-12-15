import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { S } from "../api/client";
import { renderApp } from "./helpers";

vi.mock("../components/GraphView", () => ({ GraphView: () => <div data-testid="graph" /> }));

afterEach(() => vi.unstubAllGlobals());

const n = (title: string, links: number, label = "Evergreen", subtype = "concept"): S["TopicNote"] =>
  ({ path: `${label}/${title}.md`, title, label, subtype, links });

const clusters: S["TopicClusters"] = {
  topics: [
    {
      key: "Evergreen/Tham ái.md", label: "Tham ái", label_type: "Evergreen", size: 4, by_label: { Evergreen: 3, Literature: 1 },
      links_inside: 5, links_outside: 2,
      notes: [n("Tham ái", 3), n("Bát Chánh Đạo", 2), n("Vô Minh", 2), n("The Buddha", 1, "Literature", "book")],
    },
    {
      key: "Evergreen/Apache Spark.md", label: "Apache Spark", label_type: "Evergreen", size: 3, by_label: { Evergreen: 3 },
      links_inside: 2, links_outside: 2,
      notes: [n("Apache Spark", 2), n("Databricks", 1), n("Spark DataFrame", 1)],
    },
  ],
  in_topics: 7, in_small_groups: 2, small_groups: 1, no_links: 5, error: null,
};

const ROUTE = "/knowledge/topic-clusters";
const topics = () => screen.getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("link")[0].textContent);

describe("Topic clusters", () => {
  it("is what Understand opens: the topics, largest first, and where every note is", async () => {
    renderApp("/understand", { [ROUTE]: clusters });
    expect(await screen.findByRole("table")).toBeInTheDocument();
    expect(screen.getByTestId("where")).toHaveTextContent("/understand/topic-clusters");
    expect(topics()).toEqual(clusters.topics.map((t) => t.label));
    expect(within(screen.getAllByRole("row")[1]).getByRole("img", { name: "Evergreen" })).toBeInTheDocument();
    expect(screen.getByRole("status", { name: "Notes by topic" })).toHaveTextContent(
      "2 topics · 7 notes in a topic (50%) · 2 in 1 small group (14%) · 5 without links (36%)",
    );
    expect(screen.getByRole("link", { name: "5 without links" })).toHaveAttribute("href", "/evaluate/orphans?empty=1");
    const cells = within(screen.getAllByRole("row")[1]).getAllByRole("cell").slice(1).map((c) => c.textContent);
    expect(cells).toEqual(["4 (29%)", "3", "1", "0", "0", "5", "2"]);
  });

  it("shows a share below 1% as <1%", async () => {
    renderApp("/understand/topic-clusters", { [ROUTE]: { ...clusters, no_links: 991 } });
    expect(await screen.findByRole("cell", { name: "4 (<1%)" })).toBeInTheDocument();
  });

  it("finds a topic by any note in it, without accents", async () => {
    renderApp("/understand/topic-clusters", { [ROUTE]: clusters });
    await userEvent.type(await screen.findByRole("searchbox", { name: "Filter rows" }), "buddha");
    expect(topics()).toEqual(["Tham ái"]);
    await userEvent.clear(screen.getByRole("searchbox", { name: "Filter rows" }));
    await userEvent.type(screen.getByRole("searchbox", { name: "Filter rows" }), "bat chanh");
    expect(topics()).toEqual(["Tham ái"]);
  });

  it("opens a topic from its row, with its notes, and goes back", async () => {
    renderApp("/understand/topic-clusters?q=spark", { [ROUTE]: clusters });
    await userEvent.click(await screen.findByRole("link", { name: /^Apache Spark/ }));
    expect(screen.getByTestId("where")).toHaveTextContent("/understand/topic-clusters?topic=Evergreen%2FApache+Spark.md");
    expect(screen.getByRole("heading", { name: /^Apache Spark/ })).toBeInTheDocument();
    expect(screen.getByText("3 notes (21% of all notes) · 2 links inside the topic · 2 to other topics")).toBeInTheDocument();
    expect(topics()).toEqual(["Apache Spark", "Databricks", "Spark DataFrame"]);
    await userEvent.click(screen.getByRole("link", { name: "All topics" }));
    expect(topics()).toHaveLength(2);
  });

  it("opens the topic of any note in the URL", async () => {
    renderApp(`/understand/topic-clusters?topic=${encodeURIComponent("Evergreen/Vô Minh.md")}`, { [ROUTE]: clusters });
    expect(await screen.findByRole("heading", { name: /^Tham ái/ })).toBeInTheDocument();
  });

  it("says when the note has no topic, and lists them all", async () => {
    renderApp("/understand/topic-clusters?topic=Evergreen%2FAlone.md", { [ROUTE]: clusters });
    expect(await screen.findByText(/^Alone is not in a topic now/)).toBeInTheDocument();
    expect(topics()).toHaveLength(2);
  });

  it("says what is missing without GDS", async () => {
    renderApp("/understand/topic-clusters", {
      [ROUTE]: { topics: [], in_topics: 0, in_small_groups: 0, small_groups: 0, no_links: 0, error: "GDS is not installed in this Neo4j" },
    });
    expect(await screen.findByText(/GDS is not installed in this Neo4j. Topic clusters need/)).toBeInTheDocument();
  });
});

describe("a note's topic", () => {
  const open = (path: string, responses = {}) => {
    const note: S["NoteDetail"] = {
      path, title: "A note", label: "Evergreen", subtype: "concept", aliases: [], tags: [], word_count: 1, is_empty: false,
      mtime: null, unresolved_targets: [], properties: {}, out_edges: [], in_edges: [], chunks: 0,
    };
    renderApp(`/note?path=${encodeURIComponent(path)}`, { "/note": note, ...responses });
    return screen.findByRole("heading", { name: "A note" });
  };

  it("is in the note page's header, linking to the topic", async () => {
    await open("Evergreen/Databricks.md", { [ROUTE]: clusters });
    expect(await screen.findByRole("link", { name: "Apache Spark" })).toHaveAttribute(
      "href", "/understand/topic-clusters?topic=Evergreen%2FApache+Spark.md",
    );
  });

  it("is left out when the note has none", async () => {
    await open("Evergreen/Alone.md", { [ROUTE]: clusters });
    await waitFor(() => expect(vi.mocked(fetch).mock.calls.some(([u]) => String(u).includes(ROUTE))).toBe(true));
    expect(screen.queryByText(/^Topic:/)).not.toBeInTheDocument();
  });
});
