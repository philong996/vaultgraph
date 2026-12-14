import { useState } from "react";
import { Link } from "react-router";
import type { S } from "../../api/client";
import { useHierarchyFocus } from "../../api/hooks";
import { CycleLine, HierarchyOutline, type LinkTo, TreeCards } from "../../components/HierarchyOutline";
import { Panel } from "../../components/Panel";
import { QueryState } from "../../components/QueryState";
import { focusUrl } from "../../hierarchy";

const UP = 2;
const DOWN = 2;

// Names in the panel open their note pages, so exploring stays on note pages; the focus
// page is one link away for more levels.
const notePage: LinkTo = (p) => `/note?path=${encodeURIComponent(p)}`;

function Body({ f, index, onPick }: { f: S["HierarchyFocus"]; index: number; onPick: (i: number) => void }) {
  const path = f.paths[index] as S["TreePath"] | undefined;
  return (
    <div className="hierarchy-panel">
      <CycleLine cycles={f.cycles} linkTo={notePage} />
      {path ? (
        <>
          <TreeCards f={f} index={index} onPick={onPick} row />
          <HierarchyOutline
            key={index}
            f={f}
            path={path}
            up={UP}
            down={DOWN}
            linkTo={notePage}
            moreAbove={focusUrl(f.path, { root: path.root })}
          />
        </>
      ) : (
        <p className="muted panel-pad">Not in any hierarchy yet.</p>
      )}
    </div>
  );
}

// The note in its trees, 2 levels up and 2 down. The tree picked among the cards stays in
// the panel, not the URL. Key it by the note's path, so a new note starts on its default tree.
export function HierarchyPanel({ path }: { path: string }) {
  const q = useHierarchyFocus(path, null, DOWN);
  const [chosen, setChosen] = useState<number | null>(null);
  const f = q.data?.path === path ? q.data : undefined;
  const index = chosen ?? f?.selected ?? 0;
  const shown = f?.paths[index];
  return (
    <Panel
      title="Hierarchy"
      actions={shown ? <Link to={focusUrl(path, { root: shown.root })}>Open in Hierarchy</Link> : null}
    >
      <QueryState query={q}>{(data) => <Body f={data} index={index} onPick={setChosen} />}</QueryState>
    </Panel>
  );
}
