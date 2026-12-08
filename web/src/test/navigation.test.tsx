import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { orphans, renderApp } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

describe("navigation", () => {
  it("redirects a section route without a tab to its first tab", async () => {
    renderApp("/evaluate", { "/knowledge/reading-gap": [] });
    expect(await screen.findByTestId("where")).toHaveTextContent("/evaluate/read-vs-written");
  });

  it("sends the routes from before the feature-map groups to their new place, keeping the query", async () => {
    renderApp("/gaps/orphans?q=ada", { "/knowledge/orphans": orphans });
    expect(await screen.findByTestId("where")).toHaveTextContent("/evaluate/orphans?q=ada");
  });

  it("shows the tab counts, non-empty where the tab hides empty notes", async () => {
    renderApp("/evaluate/orphans", { "/knowledge/orphans": orphans });
    const tabs = await screen.findByRole("navigation", { name: "Evaluate pages" });
    const links = await within(tabs).findAllByRole("link");
    // The feature map's order (docs/feature-map.md, Evaluate).
    expect(links.map((a) => a.textContent)).toEqual(["Read vs. written156", "Most-wanted796", "Orphans156", "Open questions20"]);
  });

  it("shows no tab bar for a section with one page", async () => {
    renderApp("/recall/search");
    expect(await screen.findByTestId("where")).toHaveTextContent("/recall/search");
    expect(screen.queryByRole("navigation", { name: "Recall pages" })).not.toBeInTheDocument();
  });

  it("has Understand's tabs: Hub notes, Hierarchy, then Relationship explanation", async () => {
    renderApp("/understand/relationship");
    const tabs = await screen.findByRole("navigation", { name: "Understand pages" });
    expect(within(tabs).getAllByRole("link").map((a) => a.textContent?.replace(/\d+$/, ""))).toEqual(
      ["Hub notes", "Hierarchy", "Relationship explanation"],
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
