import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { S } from "../api/client";
import { pageNumbers } from "../components/DataTable";
import { health, renderApp, summary } from "./helpers";

vi.mock("../components/GraphView", () => ({ GraphView: () => <div data-testid="graph" /> }));

afterEach(() => vi.unstubAllGlobals());

function link(rank: number, a: string, b: string, more: Partial<S["MissingLink"]> = {}): S["MissingLink"] {
  return {
    rank, a, b, a_label: a.split("/")[0], a_subtype: "concept", b_label: b.split("/")[0], b_subtype: "concept",
    score: 0.95 - rank / 100, a_heading: "Notes", b_heading: "Notes",
    possible_duplicate: false, ...more,
  };
}

const links: S["MissingLink"][] = [
  link(1, "Literature/Mind Part I.md", "Literature/Mind Part II.md", { possible_duplicate: true, score: 0.998, a_subtype: "article", b_subtype: "article" }),
  link(2, "Evergreen/Distal Intention.md", "Evergreen/Proximal Intention.md"),
  link(3, "Evergreen/Data Storage.md", "Literature/Delta Lake.md", { b_subtype: "article" }),
];

const noIndex = () => new Response(JSON.stringify({ detail: "no chunk_embedding index yet: run `vaultgraph embed` first" }), { status: 409 });

const rowsOf = () => within(screen.getByRole("table")).getAllByRole("row").slice(1);

describe("Connect tabs", () => {
  it("has Suggested links, then Logical inference, and /connect opens Suggested links", async () => {
    renderApp("/connect", { "/suggestions/missing-links": links });
    expect(await screen.findByTestId("where")).toHaveTextContent("/connect/missing-links");
    const tabs = await screen.findByRole("navigation", { name: "Connect pages" });
    const names = await within(tabs).findAllByRole("link");
    expect(names.map((a) => a.textContent)).toEqual(["Suggested links3", "Logical inference2"]);
  });

  it("keeps Logical inference at its route, and the old route still lands on it", async () => {
    renderApp("/connections", { "/knowledge/rules": [] });
    expect(await screen.findByText(/Nothing is written/)).toBeInTheDocument();
    expect(screen.getByTestId("where")).toHaveTextContent("/connect/logical-inference");
  });

  it("without a vector index, shows no count on Suggested links and says to run embed", async () => {
    renderApp("/connect/missing-links", {
      "/knowledge/summary": { ...summary, missing_links: null },
      "/suggestions/missing-links": noIndex,
    });
    expect(await screen.findByText(/No chunk index yet/)).toBeInTheDocument();
    const tabs = screen.getByRole("navigation", { name: "Connect pages" });
    await within(tabs).findByText("2");
    expect(within(tabs).getAllByRole("link").map((a) => a.textContent)).toEqual(["Suggested links", "Logical inference2"]);
  });
});

describe("Suggested links", () => {
  it("lists the pairs best first, with the duplicate mark and no line to paste", async () => {
    renderApp("/connect/missing-links", { "/suggestions/missing-links": links });
    await screen.findByText("Distal Intention");
    expect(rowsOf()).toHaveLength(3);
    expect(within(rowsOf()[0]).getByText("duplicate?")).toBeInTheDocument();
    expect(screen.queryByText("[[Proximal Intention]]")).not.toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: /paste/i })).not.toBeInTheDocument();
  });

  it("filters by type, duplicate, and note, from the URL", async () => {
    renderApp("/connect/missing-links?duplicate=no&label=Literature", { "/suggestions/missing-links": links });
    await screen.findByText("Delta Lake");
    expect(rowsOf()).toHaveLength(1);
  });

  it("shows a note filter as a chip that can be removed", async () => {
    const user = userEvent.setup();
    renderApp(`/connect/missing-links?note=${encodeURIComponent("Evergreen/Distal Intention.md")}`, { "/suggestions/missing-links": links });
    await screen.findByText("Proximal Intention");
    expect(rowsOf()).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: "Remove Note filter" }));
    expect(rowsOf()).toHaveLength(3);
    expect(screen.getByTestId("where")).toHaveTextContent(/^\/connect\/missing-links$/);
  });
});

const similar: S["SimilarNote"][] = [
  { path: "Evergreen/Root.md", label: "Evergreen", subtype: "concept", score: 0.93, from_heading: "Notes", from_excerpt: "mid",
    to_heading: "Notes", to_excerpt: "root", linked: true, possible_duplicate: false },
  { path: "Evergreen/Cousin.md", label: "Evergreen", subtype: "concept", score: 0.98, from_heading: "Notes", from_excerpt: "mid",
    to_heading: "Notes", to_excerpt: "cousin", linked: false, possible_duplicate: true },
];

const notePage = {
  "/note": {
    path: "Evergreen/Mid.md", title: "Mid", label: "Evergreen", subtype: "concept", aliases: [], tags: [], word_count: 12,
    is_empty: false, mtime: "2026-11-20T10:00:00Z", unresolved_targets: [], properties: {}, out_edges: [], in_edges: [], chunks: 1,
  },
  "/knowledge/most-wanted": [],
  "/knowledge/hierarchy": { roots: [], cycles: [], several_parents: [], edges: [] },
  "/neighbourhood": { center: "Evergreen/Mid.md", nodes: [], edges: [], truncated: false },
};

describe("Similar notes panel", () => {
  it("sits directly above Neighbourhood, marks linked notes, and links to the note's missing links", async () => {
    renderApp(`/note?path=${encodeURIComponent("Evergreen/Mid.md")}`, { ...notePage, "/note/similar": similar });
    const panel = await screen.findByRole("region", { name: /Similar notes/ });
    await within(panel).findByText("Cousin");
    expect(within(panel).getByText("linked")).toBeInTheDocument();
    expect(within(panel).getByText("not linked")).toBeInTheDocument();
    // Flagged like in Suggested links: only Cousin is nearly the same text.
    const dup = within(panel).getByText("duplicate?");
    expect(dup.closest("li")).toHaveTextContent("Cousin");
    expect(within(panel).getAllByText("duplicate?")).toHaveLength(1);
    expect(within(panel).getByRole("link", { name: "All suggested links of this note" })).toHaveAttribute(
      "href", "/connect/missing-links?note=Evergreen%2FMid.md",
    );
    const headings = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
    expect(headings[headings.indexOf("Similar notes") + 1]).toBe("Neighbourhood");
  });

  it("says when the note has no chunks", async () => {
    renderApp(`/note?path=${encodeURIComponent("Evergreen/Mid.md")}`, { ...notePage, "/note/similar": [] });
    expect(await screen.findByText(/no chunks, so nothing to compare/)).toBeInTheDocument();
  });
});

describe("evaluation popup", () => {
  it("opens from Suggested links and shows recall@k overall and by relation", async () => {
    const user = userEvent.setup();
    const ev: S["MissingLinkEval"] = {
      relations: 96, evaluated: 78, not_embedded: 18, model: "local:Qwen3-Embedding-0.6B",
      recall: [{ k: 5, found: 59, recall: 59 / 78 }, { k: 10, found: 67, recall: 67 / 78 }, { k: 20, found: 74, recall: 74 / 78 }],
      by_relation: [{ relation: "contribute-to", evaluated: 32, recall: [{ k: 5, found: 23, recall: 23 / 32 }, { k: 10, found: 27, recall: 27 / 32 }, { k: 20, found: 30, recall: 30 / 32 }] }],
    };
    const { fetchMock } = renderApp("/connect/missing-links", { "/suggestions/missing-links": links, "/eval/missing-links": ev });
    await screen.findByText("Distal Intention");
    expect(fetchMock.mock.calls.some(([u]) => String(u).includes("/eval/"))).toBe(false);
    await user.click(screen.getByRole("button", { name: "Evaluate the suggestions" }));
    const dialog = await screen.findByRole("dialog", { name: "How good are the suggested links?" });
    expect(await within(dialog).findByText("76%")).toBeInTheDocument();
    expect(within(dialog).getByText("(59 of 78)")).toBeInTheDocument();
    expect(within(dialog).getByText("contribute-to")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("is not on Graph health", async () => {
    const graphHealth: S["GraphHealth"] = {
      last_synced_at: null, notes: 4, empty_notes: 1, edges: 3, unresolved_targets: 0, by_label: [], by_subtype: [],
      edges_by_type: [], checks: [], duplicate_titles: [],
    };
    const { fetchMock } = renderApp("/health", { "/health": health, "/graph-health": graphHealth });
    await screen.findByRole("region", { name: "Totals" });
    expect(screen.queryByText(/Recall@|suggested links/i)).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([u]) => String(u).includes("/eval/"))).toBe(false);
  });
});

const detail: S["PairDetail"] = {
  a: "Evergreen/Distal Intention.md", b: "Evergreen/Proximal Intention.md", a_label: "Evergreen", a_subtype: "concept",
  b_label: "Evergreen", b_subtype: "concept", linked: false, score: 0.951, possible_duplicate: false,
  paste_into_a: "[[Proximal Intention]]", paste_into_b: "[[Distal Intention]]",
  chunk_pairs: [
    { score: 0.951, a: { uid: "a:0", heading: "Notes", text: "A decision made now, done later" }, b: { uid: "b:0", heading: "Notes", text: "A decision made now, done now" } },
    { score: 0.7, a: { uid: "a:1", heading: "Examples", text: "Booking a flight" }, b: { uid: "b:0", heading: "Notes", text: "A decision made now, done now" } },
  ],
  linked_to_both: [{
    path: "Evergreen/Intention.md", label: "Evergreen",
    edges: [
      { source: "Evergreen/Distal Intention.md", target: "Evergreen/Intention.md", type: "BELONG_TO", source_label: "Evergreen", target_label: "Evergreen" },
      { source: "Evergreen/Intention.md", target: "Evergreen/Proximal Intention.md", type: "LINKS_TO", source_label: "Evergreen", target_label: "Evergreen" },
    ],
  }],
};

describe("pair details", () => {
  it("opens from a row, shows the chunk pairs folded, and the notes linked to both", async () => {
    const user = userEvent.setup();
    const { fetchMock } = renderApp("/connect/missing-links", { "/suggestions/missing-links": links, "/suggestions/pair": detail });
    await screen.findByText("Distal Intention");
    await user.click(screen.getByRole("button", { name: "Details: Distal Intention and Proximal Intention" }));
    const dialog = await screen.findByRole("dialog", { name: /Distal Intention ↔ Proximal Intention/ });
    expect(screen.getByTestId("where")).toHaveTextContent("detail_a=Evergreen%2FDistal+Intention.md");
    // Every chunk pair starts folded; opening one shows both chunks.
    const first = await within(dialog).findByText("0.951", { selector: "summary .num" });
    const pair = first.closest("details")!;
    expect(pair).not.toHaveAttribute("open");
    await user.click(first);
    expect(pair).toHaveAttribute("open");
    expect(within(pair).getByText("A decision made now, done later")).toBeVisible();
    expect(within(dialog).getByText("0.951", { selector: "strong" })).toBeInTheDocument();
    // Linked to both: folded, then each link from the note it is written in to the note it points to.
    const both = within(dialog).getByText("2 links").closest("details")!;
    expect(both).not.toHaveAttribute("open");
    await user.click(within(both).getByText("2 links"));
    expect(both).toHaveAttribute("open");
    const edges = within(both).getAllByRole("listitem").map((li) => li.textContent?.replace(/\s+/g, " ").trim());
    expect(edges).toEqual(["Distal Intention— belong-to →Intention", "Intention— LINKS_TO →Proximal Intention"]);
    // Each end is a note link with its label's dot, no A/B badge.
    expect(within(both).getAllByLabelText("Evergreen")).toHaveLength(5);
    // No paste section: each note name has a button copying its link, to paste into the other note.
    expect(within(dialog).queryByText(/Paste into A/)).not.toBeInTheDocument();
    const writeText = vi.fn(async () => {});
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    await user.click(within(dialog).getByRole("button", { name: "Copy [[Proximal Intention]], to paste into Distal Intention" }));
    expect(writeText).toHaveBeenCalledWith("[[Proximal Intention]]");
    expect(within(dialog).getByRole("button", { name: "Copy [[Distal Intention]], to paste into Proximal Intention" })).toBeInTheDocument();
    expect(within(dialog).queryByText(/best chunk/)).not.toBeInTheDocument();
    expect(within(dialog).getByText("belong-to", { exact: false })).toBeInTheDocument();
    const url = new URL(String(fetchMock.mock.calls.find(([u]) => String(u).includes("/suggestions/pair"))![0]));
    expect(url.searchParams.get("b")).toBe("Evergreen/Proximal Intention.md");
  });

  it("links to how the pair is connected in the graph", async () => {
    const route = `/connect/missing-links?detail_a=${encodeURIComponent(detail.a)}&detail_b=${encodeURIComponent(detail.b)}`;
    renderApp(route, { "/suggestions/missing-links": links, "/suggestions/pair": detail });
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByRole("link", { name: "How are they connected?" })).toHaveAttribute(
      "href", `/understand/relationship?${new URLSearchParams({ a: detail.a, b: detail.b })}`,
    );
  });

  it("closes on Escape", async () => {
    const user = userEvent.setup();
    const route = `/connect/missing-links?detail_a=${encodeURIComponent(detail.a)}&detail_b=${encodeURIComponent(detail.b)}`;
    renderApp(route, { "/suggestions/missing-links": links, "/suggestions/pair": detail });
    await screen.findByRole("dialog");
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByTestId("where")).toHaveTextContent(/^\/connect\/missing-links$/);
  });
});

describe("Suggested links pages", () => {
  const many = Array.from({ length: 120 }, (_, i) =>
    link(i + 1, `Evergreen/Note ${String(i).padStart(3, "0")}.md`, `Literature/Read ${String(i).padStart(3, "0")}.md`),
  );

  it("shows 50 rows a page, with the page in the URL", async () => {
    const user = userEvent.setup();
    renderApp("/connect/missing-links", { "/suggestions/missing-links": many });
    await screen.findByText("Note 000");
    expect(rowsOf()).toHaveLength(50);
    expect(screen.getByText(/120 rows · 1–50 shown/)).toBeInTheDocument();
    const pager = screen.getByRole("navigation", { name: "Pages" });
    await user.click(within(pager).getByRole("button", { name: "Page 3" }));
    expect(rowsOf()).toHaveLength(20);
    expect(screen.getByText("Note 100")).toBeInTheDocument();
    expect(screen.getByTestId("where")).toHaveTextContent("page=3");
    expect(within(pager).getByRole("button", { name: "Next ›" })).toBeDisabled();
  });

  it("opens at the URL's page, and a filter starts again at page 1", async () => {
    const user = userEvent.setup();
    renderApp("/connect/missing-links?page=2", { "/suggestions/missing-links": many });
    await screen.findByText("Note 050");
    await user.selectOptions(screen.getByRole("combobox", { name: /Type/ }), "Evergreen");
    expect(screen.getByTestId("where")).not.toHaveTextContent("page=");
    expect(screen.getByText("Note 000")).toBeInTheDocument();
  });

  it("numbers the pages around the current one", () => {
    expect(pageNumbers(1, 3)).toEqual([1, 2, 3]);
    expect(pageNumbers(6, 66)).toEqual([1, null, 4, 5, 6, 7, 8, null, 66]);
    expect(pageNumbers(1, 66)).toEqual([1, 2, 3, null, 66]);
  });
});

describe("Note filter", () => {
  const withVietnamese = [...links, link(4, "Evergreen/Cà phê phin.md", "Literature/Sổ tay.md")];

  it("finds a note typed without accents, at either end of a pair", async () => {
    const user = userEvent.setup();
    renderApp("/connect/missing-links", { "/suggestions/missing-links": withVietnamese });
    await screen.findByText("Distal Intention");
    await user.type(screen.getByRole("combobox", { name: "Note" }), "so tay");
    await user.click(await screen.findByRole("option", { name: /Sổ tay/ }));
    expect(rowsOf()).toHaveLength(1); // Sổ tay is note B of its pair
    expect(screen.getByTestId("where")).toHaveTextContent("note=Literature%2FS%E1%BB%95+tay.md");
    // The picked note shows as a chip, and the box is gone until the chip is removed.
    expect(screen.queryByRole("combobox", { name: "Note" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Remove Note filter" }));
    expect(rowsOf()).toHaveLength(4);
  });

  it("offers each note once, with its pairs on either side counted", async () => {
    const user = userEvent.setup();
    renderApp("/connect/missing-links", { "/suggestions/missing-links": withVietnamese });
    await screen.findByText("Distal Intention");
    await user.type(screen.getByRole("combobox", { name: "Note" }), "intention");
    const options = await within(await screen.findByRole("listbox")).findAllByRole("option");
    expect(options.map((o) => o.textContent)).toEqual(["Distal Intention1", "Proximal Intention1"]);
  });
});
