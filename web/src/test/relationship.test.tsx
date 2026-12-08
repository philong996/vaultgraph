import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { S } from "../api/client";
import { renderApp } from "./helpers";

vi.mock("../components/GraphView", () => ({ GraphView: () => <div data-testid="graph" /> }));

afterEach(() => vi.unstubAllGlobals());

const ref = (path: string, label = "Evergreen"): S["NoteRef"] => ({
  path, title: path.split("/").pop()!.replace(/\.md$/, ""), label, subtype: "concept",
});
const LEAF = ref("Evergreen/Leaf.md");
const MID = ref("Evergreen/Mid.md");
const ROOT = ref("Evergreen/Root.md");
const NOTE = ref("Literature/Notes on root.md", "Literature");

const edge = (type: string, forward: boolean, more: Partial<S["StepEdge"]> = {}): S["StepEdge"] => ({
  type, relation: type.toLowerCase().replace(/_/g, "-"), forward, evidence: null, sections: [], field: null, ...more,
});

// Leaf belongs to Mid, which belongs to Root; and Leaf -> Notes on root <- ... plain links.
const typed: S["NotePath"] = {
  notes: [LEAF, MID, ROOT],
  steps: [
    { source: LEAF, target: MID, edges: [edge("BELONG_TO", true, { evidence: "(belong-to:: [[Mid]])" })] },
    { source: MID, target: ROOT, edges: [edge("BELONG_TO", true, { evidence: "(belong-to:: [[Root]])" })] },
  ],
  typed_steps: 2,
};
const plain: S["NotePath"] = {
  notes: [LEAF, NOTE, ROOT],
  steps: [
    { source: LEAF, target: NOTE, edges: [edge("LINKS_TO", true, { sections: ["Notes"] })] },
    { source: NOTE, target: ROOT, edges: [edge("LINKS_TO", false, { sections: [""] })] },
  ],
  typed_steps: 0,
};

const result = (more: Partial<S["PathExplanation"]> = {}): S["PathExplanation"] => ({
  a: LEAF, b: ROOT, hops: 6, search_hops: 12, distance: 2, paths: [typed, plain], more_paths: 3, typed_path: null,
  a_linked: true, b_linked: true, ...more,
});

const route = (a: string, b: string, extra = "") =>
  `/understand/relationship?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}${extra}`;

describe("Relationship explanation", () => {
  it("lists the paths left to right, typed steps marked, with the evidence on opening a row", async () => {
    const user = userEvent.setup();
    const { fetchMock } = renderApp(route(LEAF.path, ROOT.path), { "/path": result() });
    expect(await screen.findByText("2 steps apart")).toBeInTheDocument();
    expect(screen.getByText(/2 paths/)).toBeInTheDocument();
    expect(screen.getByText("and 3 more of the same length")).toBeInTheDocument();

    const [first, second] = document.querySelectorAll(".path-row");
    expect(within(first as HTMLElement).getAllByRole("link", { name: /^(Leaf|Mid|Root)$/ }).map((a) => a.textContent)).toEqual(["Leaf", "Mid", "Root"]);
    const typedMarks = first.querySelectorAll(".step-mark.typed");
    expect([...typedMarks].map((m) => m.textContent)).toEqual(["—belong-to→", "—belong-to→"]);
    expect([...second.querySelectorAll(".step-mark")].map((m) => m.textContent)).toEqual(["—links to→", "←links to—"]);
    expect(second.querySelector(".step-mark.typed")).toBeNull();

    await user.click(first.querySelector("summary")!.querySelector(".path-step")!);
    expect(within(first as HTMLElement).getByText("(belong-to:: [[Mid]])", { exact: false })).toBeVisible();
    expect(second.textContent).toContain("top of note");

    const url = new URL(String(fetchMock.mock.calls.find(([u]) => String(u).includes("/path"))![0]));
    expect([url.searchParams.get("a"), url.searchParams.get("b"), url.searchParams.get("hops")]).toEqual([LEAF.path, ROOT.path, null]);
  });

  it("shows a typed-only path under its own heading", async () => {
    renderApp(route(LEAF.path, ROOT.path), { "/path": result({ paths: [plain], more_paths: 0, typed_path: typed }) });
    const section = await screen.findByRole("region", { name: "Through typed relations only" });
    expect(within(section).getByText("Mid")).toBeInTheDocument();
  });

  it("says how far apart, and the button asks for those paths", async () => {
    const user = userEvent.setup();
    const { fetchMock } = renderApp(route(LEAF.path, ROOT.path), { "/path": result({ distance: 9, paths: [], more_paths: 0 }) });
    expect(await screen.findByText(/They are 9 steps apart/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Show the 9-step paths" }));
    expect(screen.getByTestId("where")).toHaveTextContent("hops=9");
    expect(fetchMock.mock.calls.some(([u]) => new URL(String(u)).searchParams.get("hops") === "9")).toBe(true);
  });

  it("with no path, names an end without links and links to comparing their text", async () => {
    renderApp(route(LEAF.path, ROOT.path), { "/path": result({ distance: null, paths: [], more_paths: 0, a_linked: false }) });
    expect(await screen.findByText("No chain of links joins them within 12 steps.")).toBeInTheDocument();
    expect(screen.getByText("Leaf has no links.")).toBeInTheDocument();
    expect(screen.queryByText("Root has no links.")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Compare their text" })).toHaveAttribute(
      "href", `/connect/missing-links?detail_a=${encodeURIComponent(LEAF.path)}&detail_b=${encodeURIComponent(ROOT.path)}`,
    );
  });

  it("picks both notes, swaps them, and keeps the pair and the length in the URL", async () => {
    const user = userEvent.setup();
    renderApp("/understand/relationship", {
      "/notes": (u: URL) => new Response(JSON.stringify(u.searchParams.get("q")?.startsWith("le") ? [LEAF] : [ROOT])),
      "/path": result(),
    });
    expect(await screen.findByText("Pick two notes to see how they are connected.")).toBeInTheDocument();
    await user.type(screen.getByRole("combobox", { name: "From note" }), "le");
    await user.click(await screen.findByRole("option", { name: /Leaf/ }));
    await user.type(screen.getByRole("combobox", { name: "To note" }), "ro");
    await user.click(await screen.findByRole("option", { name: /Root/ }));
    expect(await screen.findByText("2 steps apart")).toBeInTheDocument();
    expect(screen.getByTestId("where")).toHaveTextContent(`a=${encodeURIComponent(LEAF.path).replace(/%20/g, "+")}`);

    await user.click(screen.getByRole("button", { name: "Swap the notes" }));
    expect(new URLSearchParams(screen.getByTestId("where").textContent!.split("?")[1]).get("a")).toBe(ROOT.path);
    await user.selectOptions(screen.getByRole("combobox", { name: /within/ }), "4");
    expect(screen.getByTestId("where")).toHaveTextContent("hops=4");
  });
});

describe("links into Relationship explanation", () => {
  it("opens from the note page's box with this note and the one picked", async () => {
    const user = userEvent.setup();
    renderApp(`/note?path=${encodeURIComponent(MID.path)}`, {
      "/note": {
        path: MID.path, title: "Mid", label: "Evergreen", subtype: "concept", aliases: [], tags: [], word_count: 1,
        is_empty: false, mtime: null, unresolved_targets: [], properties: {}, out_edges: [], in_edges: [], chunks: 0,
      },
      "/knowledge/most-wanted": [],
      "/knowledge/hierarchy": { roots: [], cycles: [], several_parents: [], edges: [] },
      "/neighbourhood": { center: MID.path, nodes: [], edges: [], truncated: false },
      "/note/similar": [],
      "/notes": [ROOT],
      "/path": result({ a: MID, b: ROOT }),
    });
    await user.type(await screen.findByRole("combobox", { name: "How is this related to…" }), "ro");
    await user.click(await screen.findByRole("option", { name: /Root/ }));
    const params = new URLSearchParams(screen.getByTestId("where").textContent!.split("?")[1]);
    expect(screen.getByTestId("where")).toHaveTextContent(/^\/understand\/relationship\?/);
    expect([params.get("a"), params.get("b")]).toEqual([MID.path, ROOT.path]);
  });
});
