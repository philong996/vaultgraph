import { Link } from "react-router";
import type { S } from "../../api/client";
import { useCompass } from "../../api/hooks";
import { Compass } from "../../components/Compass";
import { Panel } from "../../components/Panel";
import { QueryState } from "../../components/QueryState";
import { edgesUrl } from "../../edgeFilters";

const notes = (n: number) => `${n} note${n === 1 ? "" : "s"}`;

// The note's typed relations as a compass. The header counts each linked note once and links
// to its edges on the Edges page, where one note can have several.
export function RelationsPanel({ path, linked }: { path: string; linked: S["LinkedNotes"] | undefined }) {
  const q = useCompass(path);
  return (
    <Panel
      title="Relations"
      className="relations-panel"
      actions={
        <>
          {linked?.links_to ? <Link to={edgesUrl({ from: path })}>Links to {notes(linked.links_to)}</Link> : null}
          {linked?.linked_from ? <Link to={edgesUrl({ to: path })}>Linked from {notes(linked.linked_from)}</Link> : null}
        </>
      }
    >
      <QueryState query={q}>{(c) => <Compass c={c} />}</QueryState>
    </Panel>
  );
}
