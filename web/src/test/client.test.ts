import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiUrl, getJson } from "../api/client";
import { API, mockApi } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

describe("API client", () => {
  it("sends every request to VITE_API_URL", async () => {
    const fetchMock = mockApi({ "/note": { ok: true } });
    await getJson("/note", { path: "Evergreen/Cà phê sữa đá.md", empty: "" });
    const url = new URL(String(fetchMock.mock.calls[0][0]));
    expect(url.origin).toBe(API);
    expect(url.pathname).toBe("/api/note");
    expect(url.searchParams.get("path")).toBe("Evergreen/Cà phê sữa đá.md");
    expect(url.searchParams.has("empty")).toBe(false);
  });

  it("says the API is not running when the request fails at the network level", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("Failed to fetch"))));
    const err = (await getJson("/health").catch((e: unknown) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(0);
    expect(err.message).toBe(`The API is not running at ${API}: run \`make serve-api\``);
  });

  it("passes the API's detail message on", async () => {
    mockApi({ "/search": () => new Response(JSON.stringify({ detail: "run `vaultgraph embed` first" }), { status: 503 }) });
    const err = (await getJson("/search").catch((e: unknown) => e)) as ApiError;
    expect(err.status).toBe(503);
    expect(err.message).toBe("run `vaultgraph embed` first");
  });

  it("builds URLs under /api", () => {
    expect(apiUrl("/knowledge/hubs", { limit: 5 })).toBe(`${API}/api/knowledge/hubs?limit=5`);
  });
});
