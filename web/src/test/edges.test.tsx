import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { S } from "../api/client";
import { applyFilter, describe as describeFilter, edgesUrl, readFilter } from "../edgeFilters";
import { counted, renderApp } from "./helpers";

const edge = (over: Partial<S["EdgeRow"]>): S["EdgeRow"] => ({
  source: "Evergreen/Leaf.md", source_label: "Evergreen", source_subtype: "concept", type: "LINKS_TO",
  target: "Evergreen/Mid.md", target_label: "Evergreen", target_subtype: "concept", kind: "link", origin: "body",
  field: null, count: 1, sections: ["Notes"], evidence: null, typed_pair: false, ...over,
});

const edges: S["EdgeRow"][] = [
  edge({ type: "BELONG_TO", kind: "relation", count: null, sections: [], evidence: "- (belong-to:: [[Mid]])", typed_pair: null }),
  edge({ typed_pair: true }), // Leaf -> Mid, the plain link of the belong-to
  edge({ source: "Evergreen/Cà phê.md", target: "Evergreen/Leaf.md", count: 2 }), // a link not typed yet
  edge({
    source: "Literature/Book.md", source_label: "Literature", source_subtype: "book", type: "AUTHORED_BY",
    target: "Reference/Ada Tran.md", target_label: "Reference", target_subtype: "people", kind: "frontmatter",
    origin: "frontmatter", field: "author", count: null, sections: [], typed_pair: null,
  }),
  edge({
    source: "Literature/Book.md", source_label: "Literature", source_subtype: "book", target: "Reference/Ada Tran.md",
    target_label: "Reference", target_subtype: "people", origin: "frontmatter", sections: ["frontmatter: author"], typed_pair: true,
  }),
];

const names = () => screen.getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell").slice(0, 3).map((c) => c.textContent?.trim()));

describe("edge filters", () => {
  it("round-trip through the URL and describe the slice", () => {
    const f = readFilter(new URLSearchParams(edgesUrl({ type: "belong-to", from_label: "Evergreen" }).split("?")[1]));
    expect(f).toEqual({ type: "belong-to", from_label: "Evergreen" });
    expect(applyFilter(edges, f)).toHaveLength(1);
    expect(describeFilter(f)).toBe("belong-to · from Evergreen");
    expect(describeFilter({})).toBe("All edges");
  });

  it("ask 'also typed' of plain links only", () => {
    expect(applyFilter(edges, { typed: "no" }).map((r) => r.source)).toEqual(["Evergreen/Cà phê.md"]);
    expect(applyFilter(edges, { typed: "yes" }).every((r) => r.type === "LINKS_TO")).toBe(true);
    expect(applyFilter(edges, { kind: "link", typed: "no" })).toHaveLength(1);
  });

  it("match a note at either end, or at one end", () => {
    expect(applyFilter(edges, { note: "Evergreen/Leaf.md" })).toHaveLength(3);
    expect(applyFilter(edges, { from: "Evergreen/Leaf.md" })).toHaveLength(2);
    expect(applyFilter(edges, { to: "Evergreen/Leaf.md" })).toHaveLength(1);
  });
});

describe("edges page", () => {
  it("shows the slice named in the URL", async () => {
    renderApp("/edges?type=belong-to", { "/edges/all": edges });
    expect(await screen.findByRole("heading", { name: "Edges: belong-to" })).toBeInTheDocument();
    expect(await screen.findByText(counted("1 row"))).toBeInTheDocument();
    expect(names()).toEqual([["Leaf", "belong-to", "Mid"]]);
    expect(screen.getByText("- (belong-to:: [[Mid]])")).toBeInTheDocument();
  });

  it("shows a frontmatter edge with its field", async () => {
    renderApp("/edges?kind=frontmatter", { "/edges/all": edges });
    await screen.findByText(counted("1 row"));
    expect(names()).toEqual([["Book", "AUTHORED_BY · author", "Ada Tran"]]);
  });

  it("shows a note filter as a chip that can be removed", async () => {
    renderApp(`/edges?note=${encodeURIComponent("Evergreen/Leaf.md")}`, { "/edges/all": edges });
    expect(await screen.findByRole("heading", { name: "Edges: of Leaf" })).toBeInTheDocument();
    expect(await screen.findByText(counted("3 rows"))).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Remove Note filter" }));
    expect(screen.getByTestId("where").textContent).toBe("/edges");
  });

  it("clears the From subtype when the From type changes", async () => {
    renderApp("/edges?from_label=Literature&from_subtype=book", { "/edges/all": edges });
    await screen.findByText(counted("2 rows"));
    fireEvent.change(within(screen.getByRole("group", { name: "Filters" })).getByLabelText("From type"), { target: { value: "Evergreen" } });
    expect(screen.getByTestId("where").textContent).toBe("/edges?from_label=Evergreen");
  });

  it("is reached from Graph health's edge counts", async () => {
    renderApp("/health", {
      "/graph-health": {
        notes: 4, empty_notes: 0, edges: 5, unresolved_targets: 0, checks: [], duplicate_titles: [], by_label: [], by_subtype: [],
        edges_by_type: [{ type: "BELONG_TO", edges: 1, link_count: 0 }],
      },
    });
    expect(await screen.findByRole("link", { name: "BELONG_TO" })).toHaveAttribute("href", "/edges?type=belong-to");
    expect(screen.getByRole("link", { name: "5" })).toHaveAttribute("href", "/edges");
  });
});
