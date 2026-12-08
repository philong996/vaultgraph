import { ApiError } from "../api/client";
import { ErrorBox } from "./QueryState";

// The API answers 409 until `vaultgraph embed` has built the vector index.
export function NoIndexOr({ error }: { error: unknown }) {
  if (error instanceof ApiError && error.status === 409) {
    return <p className="muted panel-pad">No chunk index yet: run <code>vaultgraph embed</code>.</p>;
  }
  return <ErrorBox error={error} />;
}
