// Typed fetch helpers over the backend API. Every request goes to VITE_API_URL.
import type { components } from "./schema";

export type S = components["schemas"];

export const API_URL: string = (import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8765").replace(/\/$/, "");

export class ApiError extends Error {
  // 0 when the API could not be reached at all.
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export type Params = Record<string, string | number | undefined>;

export function apiUrl(route: string, params: Params = {}): string {
  const url = new URL(`${API_URL}/api${route}`);
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== "") url.searchParams.set(k, String(v));
  }
  return url.toString();
}

export async function getJson<T>(route: string, params: Params = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(apiUrl(route, params));
  } catch {
    throw new ApiError(0, `The API is not running at ${API_URL}: run \`make serve-api\``);
  }
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") detail = body.detail;
      else if (Array.isArray(body?.detail)) detail = body.detail.map((d: { msg: string }) => d.msg).join("; ");
    } catch {
      // keep the status line
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}
