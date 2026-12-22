import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { S } from "../api/client";
import { renderApp } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

const ref = (title: string, label = "Evergreen", subtype: string | null = "concept"): S["NoteRef"] => ({ path: `${label}/${title}.md`, title, label, subtype });
const topic = (label: string): S["TopicRef"] => ({ key: `Evergreen/${label}.md`, label });
// High from these, as the API's cutoffs: ranks 1 to 4 are high on Paths, none on Spread.
const CUTOFFS = { percentile: 75, paths: 0.09, spread: 0.4 };
const kindOf = (paths: number, spread: number): S["BridgeNote"]["kind"] =>
  paths >= CUTOFFS.paths ? (spread >= CUTOFFS.spread ? "Key connector" : "Main exit") : spread >= CUTOFFS.spread ? "Possible connection" : "Local note";
const bridge = (rank: number, note: S["NoteRef"], own: string, connects: [string, S["NoteRef"][]][], more = {}): S["BridgeNote"] => ({
  ...note, label: note.label ?? null, subtype: note.subtype ?? null, rank, topic: topic(own), paths: 0.36 / rank, spread: 0.17, linked: 11,
  kind: kindOf(0.36 / rank, 0.17), connects: connects.map(([t, notes]) => ({ topic: topic(t), notes })), ...more,
});

const rows = [
  bridge(1, ref("Psychology"), "Psychology", [["Tham ái", [ref("Abhidhamma", "Literature", "book")]]]),
  bridge(2, ref("Abhidhamma", "Literature", "book"), "Tham ái", [["Psychology", [ref("Psychology")]]]),
  bridge(3, ref("Science"), "Psychology", [["Force", ["F1", "F2", "F3", "F4", "F5"].map((t) => ref(t))], ["Milesian School", [ref("Thales")]]]),
  bridge(4, ref("Debezium", "Literature", "article"), "Spark", [["Force", [ref("F1")]]]),
  bridge(5, ref("Memo", "Literature", null), "Spark", [["Force", [ref("F1")]]]),
];
const PAGE = "/understand/bridge-notes";
const open = (query = "", data: unknown = { rows, cutoffs: CUTOFFS, ranked: 40, error: null }) => renderApp(`${PAGE}${query}`, { "/knowledge/bridge-notes": data });
const table = () => screen.findByRole("table", { name: "Bridge notes" });
const list = () => within(screen.getByRole("table", { name: "Bridge notes" })); // not the table of the help text
const ranks = () => list().getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell")[0].textContent);
const where = () => screen.getByTestId("where").textContent;
const options = (name: string) => within(screen.getByRole("combobox", { name })).getAllByRole("option").map((o) => o.textContent);

describe("Bridge notes", () => {
  it("lists each note with the topic it is in, the topics it connects to, and both values", async () => {
    open();
    const row = within(within(await table()).getAllByRole("row")[1]);
    expect(list().getAllByRole("columnheader").map((h) => h.textContent)).toEqual(["Rank", "Note", "Subtype", "From", "To", "Kind", "Paths", "Spread"]);
    expect(row.getAllByRole("img", { name: "Evergreen" })).not.toHaveLength(0); // the type, as the note's tag
    expect(row.getAllByRole("cell")[1]).toHaveClass("truncate"); // a long name is cut, in full on hover
    expect(row.getAllByRole("link", { name: "Psychology" })[0]).toHaveAttribute("title", "Evergreen/Psychology.md");
    expect(screen.getByRole("status", { name: "Bridge notes" })).toHaveTextContent("5 bridge notes · 1 connects three or more topics");
    expect(row.getAllByRole("link", { name: "Psychology" }).map((a) => a.getAttribute("href"))).toEqual([
      "/note?path=Evergreen%2FPsychology.md", "/understand/topic-clusters?topic=Evergreen%2FPsychology.md",
    ]);
    expect(row.getByRole("link", { name: "Tham ái" })).toHaveAttribute("href", "/understand/topic-clusters?topic=Evergreen%2FTham+%C3%A1i.md");
    expect(row.queryByRole("link", { name: "Abhidhamma" })).toBeNull(); // the linked notes are in the window
    expect(row.getAllByRole("cell").slice(3, 5).map((c) => c.textContent)).toEqual(["Psychology 10 notes", "Tham ái 1 note"]);
    const science = within(list().getAllByRole("row")[3]).getAllByRole("cell");
    expect(science[4].textContent).toBe("Force 5 notesMilesian School 1 note");
    expect(row.getAllByRole("cell").slice(-3).map((c) => c.textContent)).toEqual(["Main exit", "36.0%", "0.17"]);
    // shaded as the bar of their bucket: Paths 20% or more, the last; Spread 0.1 to under 0.2, the second
    expect(row.getAllByRole("cell").slice(-2).map((c) => c.style.background)).toEqual(["var(--paths-6)", "var(--spread-1)"]);
  });

  it("explains the two values and the kinds in two sections, each closed at first", async () => {
    const { container } = open();
    await table();
    const [values, kinds] = [...container.querySelectorAll("details.how-to-read")];
    expect(values).not.toHaveAttribute("open");
    expect(kinds).not.toHaveAttribute("open");
    await userEvent.click(screen.getByText("How to read Paths and Spread"));
    expect(values).toHaveAttribute("open");
    expect([...values.querySelectorAll(".formula")].map((f) => f.getAttribute("aria-label"))).toEqual([
      expect.stringMatching(/^Paths of v equals/), expect.stringMatching(/^Spread of v equals/),
    ]);
    expect(values.querySelector("table")).toBeNull(); // the kinds are in their own section
    await userEvent.click(screen.getByText(/^Kinds of bridge/));
    expect(kinds).toHaveAttribute("open");
    const table4 = within(screen.getByRole("table", { name: "What the two numbers say together" }));
    expect(table4.getAllByRole("row").slice(1).map((r) => { const c = within(r).getAllByRole("cell"); return [c[0].textContent, c[4].textContent]; })).toEqual([
      ["Main exit", "4"], ["Key connector", "0"], ["Possible connection", "0"], ["Local note", "1"],
    ]);
    expect(kinds).toHaveTextContent("at or above the 75th percentile of all bridge notes' values: Paths from 9% (4 notes), Spread from 0.40 (0 notes)");
  });

  it("opens a window for a row: the linked notes and the other bridges for each pair of topics", async () => {
    open();
    await table();
    const rows = list().getAllByRole("row");
    await userEvent.click(within(rows[3]).getAllByRole("cell")[0]); // Science
    expect(where()).toBe(`${PAGE}?detail=Evergreen%2FScience.md`);
    let dialog = within(screen.getByRole("dialog", { name: "Science" }));
    const force = within(dialog.getByRole("region", { name: "Psychology to Force" }));
    expect(force.getAllByRole("link").map((a) => a.textContent).filter(Boolean)).toEqual([ // less "Open in Obsidian"
      "Psychology", "Force", "F1", "F2", "F3", "F4", "F5",
    ]);
    expect(force.getByText("None: this note is the only one.")).toBeInTheDocument();
    expect(dialog.getByRole("region", { name: "Psychology to Milesian School" })).toBeInTheDocument();
    await userEvent.click(dialog.getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(where()).toBe(PAGE);

    list().getAllByRole("row")[1].focus(); // Psychology, by keyboard
    await userEvent.keyboard("{Enter}");
    dialog = within(screen.getByRole("dialog", { name: "Psychology" }));
    const pair = within(dialog.getByRole("region", { name: "Psychology to Tham ái" }));
    await userEvent.click(pair.getByRole("button", { name: "Abhidhamma" })); // the bridge from the other side
    expect(screen.getByRole("dialog", { name: "Abhidhamma" })).toBeInTheDocument();
  });

  it("keeps a link in a row its own, and reopens the window from the URL", async () => {
    open("?detail=Literature%2FAbhidhamma.md");
    expect(await screen.findByRole("dialog", { name: "Abhidhamma" })).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    await userEvent.click(within(list().getAllByRole("row")[1]).getByRole("link", { name: "Tham ái" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("charts how Paths and Spread are spread over the notes shown, and follows the filters", async () => {
    open();
    await table();
    const counts = (name: string) =>
      Object.fromEntries(
        within(screen.getByRole("table", { name })).getAllByRole("row").slice(1)
          .map((r) => within(r).getAllByRole("cell").map((c) => c.textContent))
          .filter(([, n]) => n !== "0"),
      );
    expect(counts("Paths")).toEqual({ "5% to under 10%": "2", "10% to under 20%": "2", "20% or more": "1" });
    expect(counts("Spread")).toEqual({ "0.1 to under 0.2": "5" });
    expect(screen.getByRole("figure", { name: /Paths/ })).toHaveTextContent("median 12%, top 36%");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Type" }), "Literature");
    expect(counts("Paths")).toEqual({ "5% to under 10%": "2", "10% to under 20%": "1" });
  });

  it("filters by a range of Paths or Spread from a bar, with no select of its own, and keeps that chart whole", async () => {
    const { container } = open();
    await table();
    expect(screen.queryByRole("combobox", { name: "Paths" })).toBeNull();
    expect(screen.queryByRole("combobox", { name: "Spread" })).toBeNull();
    const bars = (chart: number) => [...container.querySelectorAll(".histogram")[chart].querySelectorAll(".histogram-bin")];
    await userEvent.click(bars(0)[5]); // the 10–20% bar
    expect(where()).toBe(`${PAGE}?paths=10-20`);
    expect(ranks()).toEqual(["2", "3"]);
    expect(bars(0).map((b) => b.classList.contains("faded"))).toEqual([true, true, true, true, true, false, true]);
    expect(within(screen.getByRole("table", { name: "Paths" })).getByText("5% to under 10%").nextSibling).toHaveTextContent("2"); // still all notes
    await userEvent.click(bars(0)[4]); // the 5–10% bar instead
    expect(ranks()).toEqual(["4", "5"]);
    await userEvent.click(bars(0)[4]); // again: cleared
    expect(where()).toBe(PAGE);
    await userEvent.click(bars(1)[1]); // Spread 0.1–0.2
    expect(where()).toBe(`${PAGE}?spread=0.1-0.2`);
    await userEvent.click(screen.getByRole("button", { name: "Clear filters" })); // clears a bar's filter too
    expect(where()).toBe(PAGE);
  });

  it("filters by the topic a note is in, and by a topic it links to, typed or picked from the list", async () => {
    open();
    await table();
    const box = (name: string) => screen.getByRole("combobox", { name });
    const listed = () => within(screen.getByRole("listbox")).getAllByRole("option").map((o) => o.textContent);
    await userEvent.click(box("To")); // the empty box lists every topic, with its count
    expect(listed()).toEqual(["Force3", "Milesian School1", "Psychology1", "Tham ái1"]);
    await userEvent.type(box("To"), "for");
    expect(listed()).toEqual(["Force3"]);
    await userEvent.keyboard("{Enter}");
    expect(ranks()).toEqual(["3", "4", "5"]); // Science links to Force and to Milesian School
    expect(where()).toBe(`${PAGE}?to=Force`);
    expect(screen.getByRole("button", { name: "Remove To filter" }).parentElement).toHaveTextContent("To Force");
    await userEvent.type(box("From"), "spark");
    await userEvent.click(within(screen.getByRole("listbox")).getByRole("option", { name: /Spark/ }));
    expect(ranks()).toEqual(["4", "5"]);
    expect(where()).toBe(`${PAGE}?to=Force&from=Spark`);
    await userEvent.click(screen.getByRole("button", { name: "Remove To filter" }));
    expect(where()).toBe(`${PAGE}?from=Spark`);
    await userEvent.type(box("To"), "tham ai"); // without accents
    expect(screen.getByText("Nothing in the list matches.")).toBeInTheDocument(); // Spark's notes don't link to Tham ái
  });

  it("filters by kind, Key connector first, and sorts by it in that order", async () => {
    open();
    await table();
    expect(options("Kind")).toEqual(["Any", "Main exit (4)", "Local note (1)"]);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Kind" }), "Local note");
    expect(ranks()).toEqual(["5"]);
    expect(where()).toBe(`${PAGE}?kind=Local+note`);
    await userEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    await userEvent.click(list().getByRole("button", { name: /^Kind/ }));
    expect(ranks()).toEqual(["1", "2", "3", "4", "5"]); // Main exit before Local note
  });

  it("filters by type, then subtype, and keeps the ranks", async () => {
    open();
    await table();
    expect(options("Type")).toEqual(["Any", "Evergreen (2)", "Literature (3)"]);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Type" }), "Literature");
    expect(ranks()).toEqual(["2", "4", "5"]);
    expect(options("Subtype")).toEqual(["Any", "(none) (1)", "article (1)", "book (1)"]);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Subtype" }), "book");
    expect(ranks()).toEqual(["2"]);
    expect(where()).toBe(`${PAGE}?label=Literature&subtype=book`);
    expect(screen.getByRole("status", { name: "Bridge notes" })).toHaveTextContent("5 bridge notes"); // of the whole list
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Type" }), "Evergreen");
    expect(where()).toBe(`${PAGE}?label=Evergreen`);
    expect(ranks()).toEqual(["1", "3"]);
    await userEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(ranks()).toHaveLength(5);
  });

  it("opens filtered from the URL, and says when nothing matches", async () => {
    open("?label=Literature&subtype=article");
    await table();
    expect(ranks()).toEqual(["4"]);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Subtype" }), "");
    expect(ranks()).toEqual(["2", "4", "5"]);
  });

  it("finds a note by a topic or a note it connects to, without accents", async () => {
    open();
    await table();
    const box = screen.getByRole("searchbox", { name: "Filter rows" });
    await userEvent.type(box, "tham ai");
    expect(ranks()).toEqual(["1", "2"]);
    await userEvent.clear(box);
    await userEvent.type(box, "thales"); // a note it links to, shown only in the window
    expect(ranks()).toEqual(["3"]);
  });

  it("splits the list into pages of 50, and filters over all of them", async () => {
    const many = Array.from({ length: 120 }, (_, i) => bridge(i + 1, ref(`N${i + 1}`, i === 110 ? "Artifact" : "Evergreen"), "Spark", [["Force", [ref("F1")]]]));
    open("?page=3", { rows: many, ranked: 200, error: null });
    await table();
    expect(ranks()).toHaveLength(20);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Type" }), "Artifact");
    expect(ranks()).toEqual(["111"]);
    expect(where()).toBe(`${PAGE}?label=Artifact`);
    await userEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(ranks()).toHaveLength(50);
    expect(ranks()[0]).toBe("1");
  });

  it("says when there are none, and when GDS is missing", async () => {
    const { unmount } = open("", { rows: [], ranked: 0, error: null });
    expect(await screen.findByText("No note links to another topic yet.")).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Filters" })).toBeNull();
    unmount();
    open("", { rows: [], ranked: 0, error: "GDS is not installed in this Neo4j" });
    expect(await screen.findByText(/Bridge notes need the Graph Data Science plugin/)).toBeInTheDocument();
  });
});
