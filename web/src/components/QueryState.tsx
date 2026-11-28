import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { ApiError } from "../api/client";

export function ErrorBox({ error }: { error: unknown }) {
  const message = error instanceof Error ? error.message : String(error);
  const offline = error instanceof ApiError && error.status === 0;
  return (
    <div className="error-box" role="alert">
      <strong>{offline ? "No connection to the API" : "Could not load this"}</strong>
      <p>{message}</p>
    </div>
  );
}

// Loading, error, or the data.
export function QueryState<T>({ query, children }: { query: UseQueryResult<T>; children: (data: T) => ReactNode }) {
  if (query.isPending) return <p className="muted loading">Loading…</p>;
  if (query.isError) return <ErrorBox error={query.error} />;
  return <>{children(query.data)}</>;
}
