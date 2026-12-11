import { useSearchParams } from "react-router";
import { useHierarchy } from "../../api/hooks";
import { NoteLink } from "../../components/NoteLink";
import { Panel } from "../../components/Panel";
import { QueryState } from "../../components/QueryState";
import { containsMatch, Tree } from "../../components/Tree";
import { searchWords } from "../../names";

export function Hierarchy() {
  const q = useHierarchy();
  const [params, setParams] = useSearchParams();
  const text = params.get("q") ?? "";
  const needle = searchWords(text);
  return (
    <section>
      <p className="lede">The trees of belong-to, instance-of, and contribute-to relations.</p>
      <QueryState query={q}>
        {(h) => {
          const problems = h.cycles.length + h.several_parents.length;
          const roots = needle.length ? h.roots.filter((r) => containsMatch(r, needle)) : h.roots;
          return (
            <>
              <Panel title="Problems" count={problems} flush>
              {problems === 0 ? (
                <p className="muted panel-pad">No cycles, and no note belongs to more than one parent.</p>
              ) : (
                <ul className="problems rows">
                  {h.cycles.map((c) => (
                    <li key={c.join("|")} className="problem">
                      <span className="problem-kind">Cycle</span>
                      <span className="inline-list path-chain">
                        {[...c, c[0]].map((p, i) => (
                          <NoteLink key={`${p}-${i}`} path={p} showLabel={false} />
                        ))}
                      </span>
                    </li>
                  ))}
                  {h.several_parents.map((s) => (
                    <li key={s.path} className="problem">
                      <span className="problem-kind">Several parents</span>
                      <NoteLink path={s.path} showLabel={false} /> belongs to{" "}
                      <span className="inline-list">
                        {s.parents.map((p) => (
                          <NoteLink key={p} path={p} showLabel={false} />
                        ))}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              </Panel>
              <Panel
                title="Trees"
                actions={
                  <>
                <input
                  type="search"
                  className="filter"
                  placeholder="Find a note in the trees"
                  aria-label="Find a note in the trees"
                  value={text}
                  onChange={(e) => setParams(e.target.value ? { q: e.target.value } : {}, { replace: true })}
                />
                <span className="row-count">{needle.length ? `${roots.length} of ${h.roots.length} trees` : `${h.roots.length} trees`}</span>
                  </>
                }
              >
              {roots.length === 0 ? (
                <p className="muted empty">{h.roots.length ? "No tree contains that note." : "No belong-to, instance-of, or contribute-to relations yet."}</p>
              ) : (
                <ul className="tree">
                  {roots.map((r) => (
                    <Tree key={r.path} node={r} needle={needle} />
                  ))}
                </ul>
              )}
              </Panel>
            </>
          );
        }}
      </QueryState>
    </section>
  );
}
