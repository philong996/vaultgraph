import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { orphans, renderApp } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

describe("navigation", () => {
  it("redirects a section route without a tab to its first tab", async () => {
    renderApp("/gaps", { "/knowledge/most-wanted": [] });
    expect(await screen.findByTestId("where")).toHaveTextContent("/gaps/most-wanted");
  });

  it("shows the tab counts, non-empty where the tab hides empty notes", async () => {
    renderApp("/gaps/orphans", { "/knowledge/orphans": orphans });
    const tabs = await screen.findByRole("navigation", { name: "Gaps pages" });
    expect(await within(tabs).findByRole("link", { name: /Most-wanted\s*796/ })).toBeInTheDocument();
    expect(within(tabs).getByRole("link", { name: /Orphans\s*156/ })).toBeInTheDocument();
    expect(within(tabs).getByRole("link", { name: /Reading gap\s*156/ })).toBeInTheDocument();
    expect(within(tabs).getByRole("link", { name: /Open questions\s*20/ })).toBeInTheDocument();
  });

  it("shows no tab bar for a section with one page", async () => {
    renderApp("/connections/rules", { "/knowledge/rules": [] });
    await screen.findByText(/Nothing is written/);
    expect(screen.queryByRole("navigation", { name: "Connections pages" })).not.toBeInTheDocument();
  });

  it("has five sections in the top bar, the current one marked", async () => {
    renderApp("/structure/hubs", { "/knowledge/hubs": { rows: [], error: null } });
    const nav = screen.getByRole("navigation", { name: "Sections" });
    expect(within(nav).getAllByRole("link").map((a) => a.textContent)).toEqual(["Home", "Gaps", "Structure", "Connections", "Search"]);
    expect(within(nav).getByRole("link", { name: "Structure" })).toHaveAttribute("aria-current", "page");
  });

  it("shows the API-down message on every page", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("Failed to fetch"))));
    const { QueryClient, QueryClientProvider } = await import("@tanstack/react-query");
    const { render } = await import("@testing-library/react");
    const { MemoryRouter } = await import("react-router");
    const { AppRoutes } = await import("../App");
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter initialEntries={["/gaps/orphans"]}>
          <AppRoutes />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/The API is not running at http:\/\/api.test:8765: run `make serve-api`/)).toBeInTheDocument();
  });
});
