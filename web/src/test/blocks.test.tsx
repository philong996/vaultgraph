import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { S } from "../api/client";
import { renderApp } from "./helpers";

vi.mock("../components/GraphView", () => ({ GraphView: () => <div data-testid="graph" /> }));

afterEach(() => vi.unstubAllGlobals());

const PATH = "Literature/Garden course.md";

const note: S["NoteDetail"] = {
  path: PATH, title: "Garden course", label: "Literature", subtype: "course", aliases: [], tags: ["literature/course"],
  word_count: 300, is_empty: false, mtime: "2026-11-20T10:00:00Z", unresolved_targets: [], properties: {},
  out_edges: [], in_edges: [], chunks: 5,
};

const match = (path: string, more: Partial<S["BlockMatch"]> = {}): S["BlockMatch"] => ({
  path, label: "Evergreen", score: 0.85, heading: "Notes", excerpt: "an excerpt", linked: false, empty: false, ...more,
});

const block = (i: number, state: S["Block"]["state"], more: Partial<S["Block"]> = {}): S["Block"] => ({
  block: i, heading_path: "Content", text: `- block ${i}`, tokens: 40, state, unresolved: [], matches: [], ...more,
});

const blocks: S["NoteBlocks"] = {
  path: PATH, label: "Literature", applies: true, min_score: 0.85, min_match_score: 0.8, min_tokens: 15,
  blocks: [
    block(0, "linked", { text: "- [[Compost basics]] feeds the soil", matches: [match("Evergreen/Compost basics.md", { linked: true, score: 0.9 })] }),
    block(1, "short", { text: "- Tiny", tokens: 3 }),
    block(2, "similar", { heading_path: "Content > Watering", matches: [match("Evergreen/Watering schedule.md")] }),
    block(3, "new", { heading_path: "Content > Watering", unresolved: ["not written yet"], matches: [match("Evergreen/Far.md", { score: 0.6 })] }),
  ],
  counts: { linked: 1, short: 1, similar: 1, new: 1 },
};

const notePage = {
  "/note": note,
  "/note/blocks": blocks,
  "/knowledge/most-wanted": [],
  "/knowledge/hierarchy": { roots: [], cycles: [], several_parents: [], edges: [] },
  "/neighbourhood": { center: PATH, nodes: [], edges: [], truncated: false },
  "/note/similar": [],
};

const rows: S["ReadingGapRow"][] = [
  { path: PATH, subtype: "course", status: "consumed", words: 300, empty: false, blocks: 4, linked_blocks: 1 },
  { path: "Literature/Unread.md", subtype: "article", status: "captured", words: 20, empty: false, blocks: 0, linked_blocks: 0 },
];

const reviewPage = { "/knowledge/reading-gap": rows, "/note/blocks": blocks };
const REVIEW = `/evaluate/reading-gap?review=${encodeURIComponent(PATH)}`;

// A block's line as rendered: the text after its bullet, the Markdown read.
const line = (text: string) => (_: string, el: Element | null) =>
  !!el?.classList.contains("md-text") && el.textContent === text;

describe("blocks review", () => {
  it("opens from a row's Blocks count and puts the note in the URL", async () => {
    renderApp("/evaluate/reading-gap", reviewPage);
    const table = await screen.findByRole("table");
    await userEvent.click(within(table).getByRole("button", { name: "Review the 4 blocks of Garden course" }));
    const where = screen.getByTestId("where").textContent ?? "";
    expect(new URLSearchParams(where.split("?")[1]).get("review")).toBe(PATH);
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText(line("Compost basics feeds the soil"))).toBeInTheDocument();
    // A row without blocks has nothing to open.
    expect(within(table).queryByRole("button", { name: /Unread/ })).not.toBeInTheDocument();
  });

  it("shows each block's text, and on its side its state, links and scores, grouped under headings", async () => {
    renderApp(REVIEW, reviewPage);
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByRole("heading", { name: "Watering" })).toBeInTheDocument();
    const linked = within(dialog).getByText(line("Compost basics feeds the soil")).closest("li") as HTMLElement;
    expect(within(linked).getByText("Linked")).toBeInTheDocument();
    expect(within(linked).getByRole("link", { name: "Compost basics" })).toBeInTheDocument();
    expect(within(linked).getByText("0.900")).toBeInTheDocument();
    expect(within(dialog).getByText(/Too short to match/)).toBeInTheDocument();
    expect(within(dialog).getByText("not written yet")).toBeInTheDocument();
    expect(within(dialog).getAllByRole("button", { name: /^Show the passage of / }).length).toBe(3);
  });

  it("shows the passage behind one note's score only when asked, for that note alone", async () => {
    renderApp(REVIEW, {
      ...reviewPage,
      "/note/blocks": {
        ...blocks,
        blocks: [block(0, "similar", {
          matches: [match("Evergreen/A.md", { excerpt: "passage of A" }), match("Evergreen/B.md", { excerpt: "passage of B" })],
        })],
        counts: { linked: 0, short: 0, similar: 1, new: 0 },
      },
    });
    const dialog = await screen.findByRole("dialog");
    const show = await within(dialog).findByRole("button", { name: "Show the passage of A" });
    expect(within(dialog).queryByText("passage of A")).not.toBeInTheDocument();
    await userEvent.click(show);
    expect(within(dialog).getByText("passage of A")).toBeInTheDocument();
    expect(within(dialog).queryByText("passage of B")).not.toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Hide the passage of A" }));
    expect(within(dialog).queryByText("passage of A")).not.toBeInTheDocument();
  });

  it("filters by state, kept in the URL", async () => {
    renderApp(REVIEW, reviewPage);
    const dialog = await screen.findByRole("dialog");
    const filter = await within(dialog).findByRole("group", { name: "Show blocks" });
    expect(within(filter).getAllByRole("button").map((b) => b.textContent)).toEqual([
      "All 4", "1 linked", "1 short", "1 similar", "1 new",
    ]);
    await userEvent.click(within(filter).getByRole("button", { name: "1 new" }));
    expect(screen.getByTestId("where")).toHaveTextContent("state=new");
    expect(within(dialog).queryByText(line("Compost basics feeds the soil"))).not.toBeInTheDocument();
    expect(within(dialog).getByText(line("block 3"))).toBeInTheDocument();
  });

  it("says why a note has no blocks", async () => {
    renderApp(REVIEW, { ...reviewPage, "/note/blocks": { ...blocks, blocks: [], counts: {} } });
    expect(await screen.findByText(/No blocks: this note has no Content section/)).toBeInTheDocument();
  });
});

describe("note page", () => {
  it("links a note with blocks to its review, and has no blocks panel", async () => {
    renderApp(`/note?path=${encodeURIComponent(PATH)}`, notePage);
    const link = await screen.findByRole("link", { name: "Review 4 blocks" });
    expect(link).toHaveAttribute("href", REVIEW);
    expect(screen.queryByRole("heading", { name: "Blocks" })).not.toBeInTheDocument();
  });

  it("has no link for a note whose blocks aren't matched", async () => {
    renderApp(`/note?path=${encodeURIComponent(PATH)}`, {
      ...notePage,
      "/note/blocks": { ...blocks, applies: false, blocks: [], counts: {} },
    });
    await screen.findByRole("heading", { name: "Similar notes" });
    expect(screen.queryByRole("link", { name: /Review .* blocks/ })).not.toBeInTheDocument();
  });
});

describe("reading gap", () => {
  it("shows each note's blocks and linked blocks", async () => {
    renderApp("/evaluate/reading-gap", { "/knowledge/reading-gap": rows });
    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("columnheader").map((h) => h.textContent)).toEqual(
      expect.arrayContaining(["Blocks", "Linked"]),
    );
    expect(within(table).getByRole("link", { name: "Garden course" })).toHaveAttribute(
      "href", `/note?path=${encodeURIComponent(PATH)}`,
    );
  });

  it("filters by progress instead of hiding notes without text, and keeps the filter in the URL", async () => {
    const all: S["ReadingGapRow"][] = [
      ...rows,
      { path: "Literature/Empty.md", subtype: "book", status: "captured", words: 0, empty: true, blocks: 0, linked_blocks: 0 },
      { path: "Literature/Done.md", subtype: "book", status: "consumed", words: 90, empty: false, blocks: 2, linked_blocks: 2 },
    ];
    renderApp("/evaluate/reading-gap", { "/knowledge/reading-gap": all });
    expect(await screen.findByText("4 rows")).toBeInTheDocument();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    const progress = screen.getByRole("combobox", { name: "Progress" });
    expect(within(progress).getAllByRole("option").map((o) => o.textContent)).toEqual([
      "Any", "Every block linked (1)", "No blocks (no Content, or not embedded) (1)", "Not started (no text) (1)", "Some blocks linked (1)",
    ]);
    await userEvent.selectOptions(progress, "not-started");
    expect(screen.getByTestId("where")).toHaveTextContent("progress=not-started");
    const table = screen.getByRole("table");
    expect(within(table).getByRole("link", { name: "Empty" })).toBeInTheDocument();
    expect(within(table).queryByRole("link", { name: "Garden course" })).not.toBeInTheDocument();
  });

  it("shows 50 rows a page, the page in the URL, and a filter starts again at page 1", async () => {
    const user = userEvent.setup();
    const many: S["ReadingGapRow"][] = Array.from({ length: 120 }, (_, i) => ({
      path: `Literature/Read ${String(i).padStart(3, "0")}.md`, subtype: i < 100 ? "book" : "article", status: "consumed",
      words: 1000 - i, empty: false, blocks: 3, linked_blocks: 1,
    }));
    renderApp("/evaluate/reading-gap", { "/knowledge/reading-gap": many });
    await screen.findByText("Read 000");
    const rowsShown = () => within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(rowsShown()).toHaveLength(50);
    expect(screen.getByText(/120 rows · 1–50 shown/)).toBeInTheDocument();
    const pager = screen.getByRole("navigation", { name: "Pages" });
    await user.click(within(pager).getByRole("button", { name: "Page 3" }));
    expect(rowsShown()).toHaveLength(20);
    expect(screen.getByTestId("where")).toHaveTextContent("page=3");
    await user.selectOptions(screen.getByRole("combobox", { name: "Subtype" }), "article");
    expect(screen.getByTestId("where")).not.toHaveTextContent("page=");
    expect(rowsShown()).toHaveLength(20);
  });

  it("opens the block matching evaluation", async () => {
    const ev: S["BlocksEval"] = {
      notes: 1, blocks: 4, short: 1, evaluated: 2,
      recall: [{ k: 1, found: 1, recall: 0.5 }, { k: 3, found: 2, recall: 1 }],
      linked_score: { count: 2, p10: 0.8, median: 0.85, p90: 0.9 },
      best_other_score: { count: 2, p10: 0.7, median: 0.75, p90: 0.8 },
      short_evaluated: 0, short_recall: [{ k: 1, found: 0, recall: 0 }, { k: 3, found: 0, recall: 0 }],
      unlinked: 2, unlinked_similar: 1, min_score: 0.8, min_tokens: 15,
    };
    renderApp("/evaluate/reading-gap", { "/knowledge/reading-gap": rows, "/eval/blocks": ev });
    await userEvent.click(await screen.findByRole("button", { name: "Evaluate the block matching" }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("4 in 1 notes")).toBeInTheDocument();
    expect(within(dialog).getByText("1 of 2")).toBeInTheDocument();
  });
});
