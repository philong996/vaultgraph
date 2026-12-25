import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { S } from "../api/client";
import { byLinks, counted, renderApp } from "./helpers";

vi.mock("../components/GraphView", () => ({ GraphView: () => <div data-testid="graph" /> }));

afterEach(() => vi.unstubAllGlobals());

const n = (title: string, links: number, label = "Evergreen", subtype = "concept"): S["TopicNote"] =>
  ({ path: `${label}/${title}.md`, title, label, subtype, links });

const clusters: S["TopicClusters"] = {
  topics: [
    {
      key: "Evergreen/Tham ái.md", label: "Tham ái", label_type: "Evergreen", size: 4, by_label: { Evergreen: 3, Literature: 1 },
      links_inside: 5, links_outside: 2, subtopics: [], no_subtopic: 0, naming: byLinks(3),
      notes: [n("Tham ái", 3), n("Bát Chánh Đạo", 2), n("Vô Minh", 2), n("The Buddha", 1, "Literature", "book")],
    },
    {
      key: "Evergreen/Apache Spark.md", label: "Apache Spark", label_type: "Evergreen", size: 3, by_label: { Evergreen: 3 },
      links_inside: 2, links_outside: 2, subtopics: [], no_subtopic: 0, naming: byLinks(2),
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
    expect(cells).toEqual(["4 (29%)", "0", "3", "1", "0", "0", "5", "2", ""]); // no topic map here: Linked topics is blank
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
    const counts = screen.getByText(/inside the topic/);
    expect(counts).toHaveTextContent("3 notes (21% of all notes) · 2 links inside the topic · 2 to other topics");
    expect([...counts.querySelectorAll(".count-number")].map((n) => n.textContent)).toEqual(["3", "21%", "2", "2"]);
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

describe("why a topic has its name", () => {
  const [spark] = clusters.topics.slice(1);
  const open = (more: Partial<S["Topic"]>) =>
    renderApp("/understand/topic-clusters?topic=Evergreen%2FDatabricks.md", { [ROUTE]: { ...clusters, topics: [{ ...spark, ...more }] } });
  const why = (text: string) => screen.findByText(counted(text), { selector: "[role=note]" });
  const broadest = (title: string, below: number) => ({ path: `Evergreen/${title}.md`, title, below });

  it("says how many notes are below the broadest note, when that names it", async () => {
    open({ key: "Evergreen/Databricks.md", label: "Databricks", naming: { rule: "hierarchy", links: 1, broadest: broadest("Databricks", 2), min_share: 0.3 } });
    const line = await why("Named after Databricks, its broadest note, with 2 of the topic's 3 notes (66%) below it in the hierarchy (at least 30% needed).");
    expect(within(line).getByRole("link", { name: "Databricks" })).toHaveAttribute("href", "/note?path=Evergreen%2FDatabricks.md");
  });

  it("says how close the broadest note is, when the most linked one names it", async () => {
    // 29.7% reads as 29%, never as the minimum it misses.
    open({ size: 37, naming: { ...byLinks(2), broadest: broadest("Databricks", 11) } });
    await why(
      "Named after Apache Spark, its most linked Evergreen or Reference note (2 links here). " +
        "The broadest is Databricks, with 11 of the topic's 37 notes (29%) below it in the hierarchy: under the 30% needed to name it.",
    );
  });

  it("says when the most linked note is also the broadest", async () => {
    open({ size: 10, naming: { ...byLinks(2), broadest: broadest("Apache Spark", 1) } });
    await why(
      "Named after Apache Spark, its most linked Evergreen or Reference note (2 links here). " +
        "It is also the broadest, with 1 of the topic's 10 notes (10%) below it in the hierarchy: under the 30% needed to name it.",
    );
  });

  it("says when no note has others below it, and when a topic has only other types", async () => {
    open({ label_type: "Literature" });
    await why("Named after Apache Spark, its most linked note (2 links here). No note has others below it in the hierarchy.");
  });

  it("gives a short version on the names in the list", async () => {
    const naming = { rule: "hierarchy" as const, links: 1, broadest: broadest("Databricks", 2), min_share: 0.3 };
    renderApp("/understand/topic-clusters", { [ROUTE]: { ...clusters, topics: [clusters.topics[0], { ...spark, naming }] } });
    const table = within(await screen.findByRole("table"));
    expect(table.getByRole("link", { name: "Tham ái" })).toHaveAttribute("title", "Named by links: linked with 3 of 4 notes");
    expect(table.getByRole("link", { name: "Apache Spark" })).toHaveAttribute("title", "Named by hierarchy: 2 of 3 notes (66%) are below it");
  });
});

describe("a topic split into subtopics", () => {
  const topic = (label: string, notes: S["TopicNote"][], more: Partial<S["Topic"]> = {}): S["Topic"] => ({
    key: notes[0].path, label, label_type: "Evergreen", size: notes.length, by_label: {}, links_inside: 1, links_outside: 1,
    naming: byLinks(), notes, subtopics: [], no_subtopic: 0, ...more,
  });
  const [a, b, c, d, e] = [n("Alpha", 4), n("Beta", 3), n("Gamma", 2), n("Delta", 1), n("Epsilon", 1)];
  const whole = (subtopics: S["Topic"][]): S["TopicClusters"] => ({
    ...clusters, topics: [topic("Alpha", [a, b, c, d, e], { subtopics, no_subtopic: 1 })],
  });
  const split = whole([topic("Alpha", [a, d]), topic("Beta", [b, c])]);
  const open = (data = split, more = "") => {
    renderApp(`/understand/topic-clusters?topic=${encodeURIComponent(e.path)}${more}`, { [ROUTE]: data });
    return screen.findByRole("table");
  };
  const rows = () => screen.getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell")[0].textContent);

  const expandAll = () => userEvent.click(screen.getByRole("button", { name: "Expand all" }));

  it("shows its subtopics, collapsed, and expands one", async () => {
    await open();
    expect(rows()).toEqual(["Alpha2 notes", "Beta2 notes", "In no subtopic1 note"]);
    const beta = screen.getByRole("button", { name: /^Beta/ });
    expect(beta).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(beta);
    expect(beta).toHaveAttribute("aria-expanded", "true");
    expect(rows()).toEqual(["Alpha2 notes", "Beta2 notes", "Beta", "Gamma", "In no subtopic1 note"]);
    await userEvent.click(beta);
    expect(rows()).toHaveLength(3);
  });

  it("shows a subtopic's type, subtype, and links inside in the columns", async () => {
    await open();
    const cells = (i: number) => within(screen.getAllByRole("row")[i]).getAllByRole("cell").slice(1).map((c) => c.textContent);
    expect(cells(1)).toEqual(["Evergreen", "concept", "1"]);
    expect(cells(3)).toEqual(["", "", ""]); // in no subtopic
  });

  it("collapses and expands every group", async () => {
    await open();
    const [collapse, expand] = ["Collapse all", "Expand all"].map((name) => screen.getByRole("button", { name }));
    expect(collapse).toBeDisabled();
    await userEvent.click(expand);
    expect(rows()).toEqual(["Alpha2 notes", "Alpha", "Delta", "Beta2 notes", "Beta", "Gamma", "In no subtopic1 note", "Epsilon"]);
    expect(expand).toBeDisabled();
    await userEvent.click(collapse);
    expect(rows()).toHaveLength(3);
  });

  it("sorts inside the groups, which keep their order", async () => {
    await open(split, "&sort=path&dir=desc");
    await expandAll();
    expect(rows()).toEqual(["Alpha2 notes", "Delta", "Alpha", "Beta2 notes", "Gamma", "Beta", "In no subtopic1 note", "Epsilon"]);
  });

  it("filters to the groups with a match, and leaves a collapsed one collapsed", async () => {
    await open();
    await userEvent.type(screen.getByRole("searchbox", { name: "Filter rows" }), "gamma");
    expect(rows()).toEqual(["Beta1 of 2 notes"]);
    await userEvent.click(screen.getByRole("button", { name: /^Beta/ }));
    expect(rows()).toEqual(["Beta1 of 2 notes", "Gamma"]);
  });

  it("nests a third layer", async () => {
    await open(whole([topic("Alpha", [a, b, c, d], { subtopics: [topic("Alpha", [a, b]), topic("Gamma", [c, d])] })]));
    await expandAll();
    expect(rows()).toEqual(["Alpha4 notes", "Alpha2 notes", "Alpha", "Beta", "Gamma2 notes", "Gamma", "Delta", "In no subtopic1 note", "Epsilon"]);
    await userEvent.click(screen.getAllByRole("button", { name: /^Alpha/ })[1]);
    expect(rows()).toEqual(["Alpha4 notes", "Alpha2 notes", "Gamma2 notes", "Gamma", "Delta", "In no subtopic1 note", "Epsilon"]);
  });

  it("has no groups or buttons when the topic is not split", async () => {
    await open(whole([]));
    expect(rows()).toEqual(["Alpha", "Beta", "Gamma", "Delta", "Epsilon"]);
    expect(screen.queryByRole("button", { name: "Collapse all" })).not.toBeInTheDocument();
  });

  it("is flat in the list of topics", async () => {
    renderApp("/understand/topic-clusters", { [ROUTE]: split });
    await screen.findByRole("table");
    expect(rows()).toEqual(["Alpha"]);
    expect(screen.queryByRole("button", { name: "Collapse all" })).not.toBeInTheDocument();
  });
});
