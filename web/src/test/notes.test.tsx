import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { S } from "../api/client";
import { applyFilter, describe as describeFilter, notesUrl, readFilter } from "../noteFilters";
import { counted, renderApp } from "./helpers";

const row = (over: Partial<S["NoteRow"]>): S["NoteRow"] => ({
  path: "x.md", title: "x", label: "Evergreen", subtype: "concept", tags: [], words: 10, empty: false,
  mtime: "2026-11-01T00:00:00Z", links_in: 1, links_out: 1, typed: 0, unresolved: 0, chunks: 1, ...over,
});

const notes: S["NoteRow"][] = [
  row({ path: "Evergreen/Cà phê.md", title: "Cà phê" }),
  row({ path: "Literature/Book.md", title: "Book", label: "Literature", subtype: "book", typed: 2 }),
  row({ path: "Literature/Paper.md", title: "Paper", label: "Literature", subtype: "paper", tags: ["ml"] }),
  row({ path: "Reference/Empty.md", title: "Empty", label: "Reference", subtype: null, words: 0, empty: true, links_in: 0, links_out: 0, chunks: 0 }),
];

describe("note filters", () => {
  it("round-trip through the URL and match rows", () => {
    const f = readFilter(new URLSearchParams(notesUrl({ label: "Literature", typed: "yes" }).split("?")[1]));
    expect(f).toEqual({ label: "Literature", typed: "yes" });
    expect(applyFilter(notes, f).map((r) => r.title)).toEqual(["Book"]);
    expect(describeFilter(f)).toBe("Literature · with typed relations");
  });

  it("match a missing subtype as (none), a tag, and not-linked notes", () => {
    expect(applyFilter(notes, { subtype: "(none)" }).map((r) => r.title)).toEqual(["Empty"]);
    expect(applyFilter(notes, { tag: "ml" }).map((r) => r.title)).toEqual(["Paper"]);
    expect(applyFilter(notes, { linked: "no", empty: "yes" }).map((r) => r.title)).toEqual(["Empty"]);
  });

  it("ignore unknown parameters and bad yes/no values", () => {
    expect(readFilter(new URLSearchParams("empty=maybe&sort=words&label=Reference"))).toEqual({ label: "Reference" });
  });
});

describe("notes page", () => {
  it("shows the slice named in the URL", async () => {
    renderApp("/notes?label=Literature", { "/notes/all": notes });
    expect(await screen.findByRole("heading", { name: "Notes: Literature" })).toBeInTheDocument();
    expect(await screen.findByText(counted("2 rows"))).toBeInTheDocument();
    expect(screen.queryByText("Cà phê")).not.toBeInTheDocument();
  });

  it("narrows the subtypes to the chosen type, and clears the subtype when the type changes", async () => {
    renderApp("/notes?label=Literature&subtype=book", { "/notes/all": notes });
    await screen.findByText(counted("1 row"));
    const filters = screen.getByRole("group", { name: "Filters" });
    const subtype = within(filters).getByLabelText("Subtype");
    expect(within(subtype).getAllByRole("option").map((o) => o.textContent)).toEqual(["Any", "book (1)", "paper (1)"]);
    fireEvent.change(within(filters).getByLabelText("Type"), { target: { value: "Evergreen" } });
    expect(screen.getByTestId("where").textContent).toBe("/notes?label=Evergreen");
    fireEvent.click(within(filters).getByRole("button", { name: "Clear filters" }));
    expect(screen.getByTestId("where").textContent).toBe("/notes");
  });

  it("is reached from the graph health metrics", async () => {
    renderApp("/health", {
      "/graph-health": {
        notes: 4, empty_notes: 1, edges: 3, unresolved_targets: 0, checks: [], duplicate_titles: [], edges_by_type: [],
        by_label: [{ label: "Literature", notes: 2 }],
        by_subtype: [{ label: "Reference", subtype: "(none)", notes: 1 }],
      },
      "/notes/all": notes,
    });
    expect(await screen.findByRole("link", { name: "Literature" })).toHaveAttribute("href", "/notes?label=Literature");
    expect(screen.getByRole("link", { name: "(none)" })).toHaveAttribute("href", "/notes?label=Reference&subtype=%28none%29");
    expect(screen.getByRole("link", { name: "(1 empty)" })).toHaveAttribute("href", "/notes?empty=yes");
    fireEvent.click(screen.getByRole("link", { name: "(none)" }));
    expect(await screen.findByRole("heading", { name: "Notes: Reference · (none)" })).toBeInTheDocument();
    expect(await screen.findByText(counted("1 row"))).toBeInTheDocument();
  });
});
