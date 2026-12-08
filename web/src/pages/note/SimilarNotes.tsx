import { Link } from "react-router";
import { useSimilarNotes } from "../../api/hooks";
import { NoteLink } from "../../components/NoteLink";
import { Panel } from "../../components/Panel";
import { missingLinksUrl } from "../../missingLinkFilters";
import { NoIndexOr } from "../../components/NoIndex";
import { DetailsButton } from "../connect/PairDetail";

// The notes nearest to this one by their chunks' vectors, linked or not. Its own request,
// so it never holds up the rest of the note page.
export function SimilarNotes({ path }: { path: string }) {
  const q = useSimilarNotes(path);
  const unlinked = q.data?.filter((r) => !r.linked).length;
  return (
    <Panel
      title="Similar notes"
      count={q.data?.length}
      actions={unlinked ? <Link to={missingLinksUrl({ note: path })}>All suggested links of this note</Link> : undefined}
      flush
    >
      {q.isPending ? <p className="muted panel-pad loading">Loading…</p> : null}
      {q.isError ? <NoIndexOr error={q.error} /> : null}
      {q.data && q.data.length === 0 ? <p className="muted panel-pad">This note has no chunks, so nothing to compare.</p> : null}
      {q.data && q.data.length ? (
        <ul className="rows similar">
          {q.data.map((r) => (
            <li key={r.path}>
              <NoteLink path={r.path} label={r.label} />
              <span className="similar-meta">
                <span className="muted num">{r.score.toFixed(3)}</span>
                {r.possible_duplicate ? (
                  <span className="badge duplicate" title="The two notes are nearly the same text">
                    duplicate?
                  </span>
                ) : null}
                <span className={r.linked ? "muted" : "unlinked"}>{r.linked ? "linked" : "not linked"}</span>
                <DetailsButton a={path} b={r.path} label="Compare" />
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </Panel>
  );
}
