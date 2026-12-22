import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SECTIONS } from "../sections";
import { orphans, renderApp } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

describe("navigation", () => {
  it("redirects a section route without a tab to its first tab", async () => {
    renderApp("/evaluate", { "/knowledge/reading-gap": [] });
    expect(await screen.findByTestId("where")).toHaveTextContent("/evaluate/reading-gap");
  });

  it("sends the routes from before the feature-map groups to their new place, keeping the query", async () => {
    renderApp("/gaps/orphans?q=ada", { "/knowledge/orphans": orphans });
    expect(await screen.findByTestId("where")).toHaveTextContent("/evaluate/orphans?q=ada");
  });

  it("shows the tabs in the feature map's order, by name, with what each is for on hover", async () => {
    renderApp("/evaluate/orphans", { "/knowledge/orphans": orphans });
    const tabs = await screen.findByRole("navigation", { name: "Evaluate pages" });
    const links = within(tabs).getAllByRole("link");
    // The feature map's order (docs/feature-map.md, Evaluate).
    expect(links.map((a) => a.textContent)).toEqual(["Reading gap", "Most-wanted", "Orphans", "Open questions"]);
    expect(links[2]).toHaveAttribute("title", "Notes with no link in or out.");
  });

  it("gives every tab a description", () => {
    const tabs = SECTIONS.flatMap((s) => s.tabs);
    expect(tabs.length).toBeGreaterThan(0);
    for (const t of tabs) expect(t.description.trim(), t.id).not.toBe("");
  });

  it("lists each feature on Home with what it is for, and no counts", async () => {
    renderApp("/");
    const cards = await screen.findAllByRole("article");
    for (const s of SECTIONS.filter((s) => ["connect", "understand", "evaluate"].includes(s.id))) {
      const card = cards.find((c) => within(c).queryByRole("heading", { name: s.question }))!;
      expect(card, s.id).toBeTruthy();
      for (const t of s.tabs) {
        expect(within(card).getByRole("link", { name: t.label })).toBeInTheDocument();
        expect(within(card).getByText(t.description)).toBeInTheDocument();
      }
    }
    const search = screen.getByRole("search");
    expect(within(search).getByText(SECTIONS.find((s) => s.id === "recall")!.tabs[0].description)).toBeInTheDocument();
  });

  it("shows no tab bar for a section with one page", async () => {
    renderApp("/recall/search");
    expect(await screen.findByTestId("where")).toHaveTextContent("/recall/search");
    expect(screen.queryByRole("navigation", { name: "Recall pages" })).not.toBeInTheDocument();
  });

  it("has Understand's tabs: Topic clusters, Bridge notes, Hub notes, Hierarchy, then Relationship explanation", async () => {
    renderApp("/understand/relationship");
    const tabs = await screen.findByRole("navigation", { name: "Understand pages" });
    expect(within(tabs).getAllByRole("link").map((a) => a.textContent)).toEqual(
      ["Topic clusters", "Bridge notes", "Hub notes", "Hierarchy", "Relationship explanation"],
    );
  });

  it("has the feature map's groups in the top bar, in its order, the current one marked", async () => {
    renderApp("/understand/hubs", { "/knowledge/hubs": { rows: [], error: null } });
    const nav = screen.getByRole("navigation", { name: "Sections" });
    expect(within(nav).getAllByRole("link").map((a) => a.textContent)).toEqual(["Home", "Graph health", "Connect", "Understand", "Evaluate", "Recall"]);
    expect(within(nav).getByRole("link", { name: "Understand" })).toHaveAttribute("aria-current", "page");
  });

  it("shows the API-down message on every page", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("Failed to fetch"))));
    const { QueryClient, QueryClientProvider } = await import("@tanstack/react-query");
    const { render } = await import("@testing-library/react");
    const { MemoryRouter } = await import("react-router");
    const { AppRoutes } = await import("../App");
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter initialEntries={["/evaluate/orphans"]}>
          <AppRoutes />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/The API is not running at http:\/\/api.test:8765: run `make serve-api`/)).toBeInTheDocument();
  });
});
