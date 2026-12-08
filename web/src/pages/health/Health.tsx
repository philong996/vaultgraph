import { Link } from "react-router";
import { useGraphHealth, useHealth } from "../../api/hooks";
import { NoteLink } from "../../components/NoteLink";
import { Panel } from "../../components/Panel";
import { QueryState } from "../../components/QueryState";
import { edgesUrl } from "../../edgeFilters";
import { relationName } from "../../names";
import { notesUrl } from "../../noteFilters";
import { LabelMark } from "../../components/LabelMark";

function Cells({ row }: { row: Record<string, unknown> }) {
  return (
    <>
      {Object.values(row).map((v, i) => (
        <td key={i}>{Array.isArray(v) ? v.join(", ") : String(v ?? "")}</td>
      ))}
    </>
  );
}

export function Health() {
  const health = useHealth();
  const gh = useGraphHealth();
  return (
    <section className="health-page">
      <h1>Graph health</h1>
      <QueryState query={health}>
        {(h) => (
          <Panel title="System" flush>
          <dl className="facts">
            <div><dt>Neo4j</dt><dd>{h.neo4j ? h.neo4j_uri : <span className="bad">{h.error}</span>}</dd></div>
            <div><dt>Vault</dt><dd>{h.vault}</dd></div>
            <div><dt>Last sync</dt><dd>{h.last_synced_at ? new Date(h.last_synced_at).toLocaleString() : "never"}</dd></div>
            <div><dt>Graph Data Science</dt><dd>{h.gds === null ? "unknown" : h.gds ? "installed" : "not installed"}</dd></div>
          </dl>
          </Panel>
        )}
      </QueryState>
      <QueryState query={gh}>
        {(g) => (
          <>
            <Panel title="Totals" flush>
            <dl className="facts totals">
              <div><dt>Notes</dt><dd><Link to={notesUrl()}>{g.notes}</Link> <Link to={notesUrl({ empty: "yes" })} className="muted">({g.empty_notes} empty)</Link></dd></div>
              <div><dt>Edges</dt><dd><Link to={edgesUrl()}>{g.edges}</Link></dd></div>
              <div><dt>Unresolved targets</dt><dd><Link to="/evaluate/most-wanted">{g.unresolved_targets}</Link></dd></div>
              <div><dt>Duplicate titles</dt><dd>{g.duplicate_titles.length}</dd></div>
              {health.data ? (
                <div><dt>Vector index</dt><dd>{health.data.vector_index ? <Link to={notesUrl({ embedded: "yes" })}>{health.data.chunks} chunks</Link> : "none: run `vaultgraph embed`"}</dd></div>
              ) : null}
            </dl>
            </Panel>
            <Panel title="Checks" count={g.checks.length} flush>
            <ul className="checks rows">
              {g.checks.map((c) => (
                <li key={c.name} className={c.passed ? "pass" : "fail"}>
                  <span className="check-mark" aria-hidden="true">{c.passed ? "✓" : "✕"}</span>
                  <span className="visually-hidden">{c.passed ? "Passed:" : "Failed:"}</span> {c.title}
                  {!c.passed ? (
                    <details>
                      <summary>{c.rows.length} rows</summary>
                      <table>
                        <tbody>
                          {c.rows.map((r, i) => (
                            <tr key={i}><Cells row={r} /></tr>
                          ))}
                        </tbody>
                      </table>
                    </details>
                  ) : null}
                </li>
              ))}
            </ul>
            </Panel>
            <div className="columns three">
              <Panel title="Notes by type" flush>
                <table>
                  <tbody>
                    {g.by_label.map((r) => (
                      <tr key={r.label}><td><LabelMark label={r.label} hidden /> <Link to={notesUrl({ label: r.label })}>{r.label}</Link></td><td className="num"><Link to={notesUrl({ label: r.label })}>{r.notes}</Link></td></tr>
                    ))}
                  </tbody>
                </table>
              </Panel>
              <Panel title="Notes by subtype" flush>
                <table>
                  <tbody>
                    {g.by_subtype.map((r) => (
                      <tr key={`${r.label}/${r.subtype}`}><td>{r.label}</td><td><Link to={notesUrl({ label: r.label, subtype: r.subtype })}>{r.subtype}</Link></td><td className="num"><Link to={notesUrl({ label: r.label, subtype: r.subtype })}>{r.notes}</Link></td></tr>
                    ))}
                  </tbody>
                </table>
              </Panel>
              <Panel title="Edges by type" flush>
                <table>
                  <tbody>
                    {g.edges_by_type.map((r) => (
                      <tr key={r.type}><td><Link to={edgesUrl({ type: relationName(r.type) })}>{r.type}</Link></td><td className="num"><Link to={edgesUrl({ type: relationName(r.type) })}>{r.edges}</Link></td></tr>
                    ))}
                  </tbody>
                </table>
              </Panel>
            </div>
            <Panel title="Duplicate titles" count={g.duplicate_titles.length} flush>
            {g.duplicate_titles.length === 0 ? (
              <p className="muted panel-pad">None: every title is unique.</p>
            ) : (
              <ul className="plain-list rows">
                {g.duplicate_titles.map((d) => (
                  <li key={d.title_key} className="inline-list">
                    {d.paths.map((p) => <NoteLink key={p} path={p} />)}
                  </li>
                ))}
              </ul>
            )}
            </Panel>
          </>
        )}
      </QueryState>
    </section>
  );
}
