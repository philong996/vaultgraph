import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router";
import { vi } from "vitest";
import { AppRoutes } from "../App";
import type { S } from "../api/client";

export const API = "http://api.test:8765";

export const health: S["Health"] = {
  neo4j: true, neo4j_uri: "bolt://localhost:7687", error: null, gds: true, vault: "/v/My Vault", vault_name: "My Vault",
  last_synced_at: "2026-11-27T05:29:47Z", notes: 4, chunks: 3, vector_index: true, embedder_loaded: false,
};

export const summary: S["KnowledgeSummary"] = {
  last_synced_at: "2026-11-27T05:29:47Z", most_wanted: 796, orphans: 423, orphans_empty: 267, reading_gap: 404,
  reading_gap_not_started: 248, open_questions: 20, hubs: 50, hubs_error: null, hierarchy_edges: 21,
  hierarchy_roots: 10, hierarchy_problems: 0, rule_candidates: 2, missing_links: 3,
};

export const orphans: S["OrphanRow"][] = [
  { path: "Evergreen/Bốn mùa trong năm.md", label: "Evergreen", subtype: "concept", words: 120, empty: false },
  { path: "Reference/Ada Tran.md", label: "Reference", subtype: "person", words: 30, empty: false },
  { path: "Evergreen/Cà phê.md", label: "Evergreen", subtype: "concept", words: 75, empty: false },
  { path: "Evergreen/Empty.md", label: "Evergreen", subtype: null, words: 0, empty: true },
];

export type Responses = Record<string, unknown | ((url: URL) => Response)>;

// fetch() answering by route (the path after /api); unknown routes are 404.
export function mockApi(responses: Responses) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = new URL(String(input));
    const route = url.pathname.replace(/^\/api/, "");
    const r = responses[route];
    if (typeof r === "function") return (r as (u: URL) => Response)(url);
    if (r === undefined) return new Response(JSON.stringify({ detail: `no mock for ${route}` }), { status: 404 });
    return new Response(JSON.stringify(r), { status: 200, headers: { "content-type": "application/json" } });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function Where() {
  const loc = useLocation();
  return <output data-testid="where">{loc.pathname + loc.search}</output>;
}

export function renderApp(route: string, responses: Responses = {}) {
  const fetchMock = mockApi({ "/health": health, "/knowledge/summary": summary, ...responses });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const view = render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[route]}>
        <AppRoutes />
        <Where />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return { ...view, fetchMock };
}
