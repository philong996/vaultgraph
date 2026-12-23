import { fireEvent, render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ExpandAll, NoteGroupTable, useNoteGroups } from "../components/NoteGroupTable";
import { health, mockApi } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

// Rows of another page than the note page: words, not relations.
interface Row { path: string; title: string; label: string | null; subtype: string | null; words: number }
const row = (label: string | null, subtype: string | null, title: string, words = 1): Row => ({ path: `${title}.md`, title, label, subtype, words });
const ROWS = [
  row(null, null, "Loose"), row("Literature", null, "Plain"), row("Literature", "chapter", "Ch", 7), row("Literature", "article", "Zed"),
  row("Literature", "article", "Art"), row("Evergreen", "concept", "Idea"),
];

function Table({ rows = ROWS, start, resetKey }: { rows?: Row[]; start?: "types" | "all"; resetKey?: string }) {
  const groups = useNoteGroups(rows, start, resetKey);
  return (
    <>
      <ExpandAll groups={groups} />
      <NoteGroupTable groups={groups} columns={[{ key: "words", label: "Words", value: (r) => r.words }]} />
    </>
  );
}

const wrap = (ui: React.ReactElement) => (
  <QueryClientProvider client={new QueryClient()}><MemoryRouter>{ui}</MemoryRouter></QueryClientProvider>
);
const show = (ui: React.ReactElement) => {
  mockApi({ "/health": health });
  return render(wrap(ui));
};
const headings = () => screen.getAllByRole("heading").map((h) => h.textContent);
const button = (name: RegExp | string) => screen.getByRole("button", { name });

describe("NoteGroupTable", () => {
  it("starts with the type and subtype headings only, in order, those without a type or subtype last", () => {
    show(<Table />);
    expect(headings()).toEqual(["Evergreen 1", "concept 1", "Literature 4", "article 2", "chapter 1", "no subtype 1", "Other 1", "no subtype 1"]);
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(button("Literature 4")).toHaveAttribute("aria-expanded", "true");
    expect(button("article 2")).toHaveAttribute("aria-expanded", "false");
  });

  it("opens a subtype as a table with the caller's columns, rows in the order given", () => {
    show(<Table />);
    fireEvent.click(button("article 2"));
    const table = screen.getByRole("table", { name: "Literature, article" });
    expect(within(table).getAllByRole("columnheader").map((h) => h.textContent)).toEqual(["Note", "Words"]);
    expect(within(table).getAllByRole("row").slice(1).map((r) => r.textContent)).toEqual(["Zed1", "Art1"]);
    expect(within(table).getByRole("link", { name: "Zed" })).toHaveAttribute("href", "/note?path=Zed.md");
    fireEvent.click(button("Literature 4"));
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(headings()).not.toContain("article 2");
  });

  it("expands every group, and collapses every subtype when one is open", () => {
    show(<Table />);
    fireEvent.click(button("Evergreen 1")); // a closed type opens too
    fireEvent.click(button("Expand all"));
    expect(screen.getAllByRole("table")).toHaveLength(5);
    fireEvent.click(button("Collapse all"));
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(headings()).toHaveLength(8);
  });

  it("returns to its start with a new resetKey, not with new rows", () => {
    const { rerender } = show(<Table resetKey="a" />);
    fireEvent.click(button("article 2"));
    rerender(wrap(<Table resetKey="a" rows={ROWS.slice(1)} />));
    expect(screen.getAllByRole("table")).toHaveLength(1);
    rerender(wrap(<Table resetKey="b" start="all" />));
    expect(screen.getAllByRole("table")).toHaveLength(5);
    rerender(wrap(<Table resetKey="c" />));
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });
});
