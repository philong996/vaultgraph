import { useGraphHealth, useHealth } from "../../api/hooks";
import { NoteLink } from "../../components/NoteLink";
import { QueryState } from "../../components/QueryState";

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
          <dl className="facts">
            <div><dt>Neo4j</dt><dd>{h.neo4j ? h.neo4j_uri : <span className="bad">{h.error}</span>}</dd></div>
            <div><dt>Vault</dt><dd>{h.vault}</dd></div>
            <div><dt>Last sync</dt><dd>{h.last_synced_at ? new Date(h.last_synced_at).toLocaleString() : "never"}</dd></div>
            <div><dt>Graph Data Science</dt><dd>{h.gds === null ? "unknown" : h.gds ? "installed" : "not installed"}</dd></div>
            <div><dt>Vector index</dt><dd>{h.vector_index ? `${h.chunks} chunks` : "none: run `vaultgraph embed`"}</dd></div>
          </dl>
        )}
      </QueryState>
      <QueryState query={gh}>
        {(g) => (
          <>
            <dl className="facts totals">
              <div><dt>Notes</dt><dd>{g.notes} <span className="muted">({g.empty_notes} empty)</span></dd></div>
              <div><dt>Edges</dt><dd>{g.edges}</dd></div>
              <div><dt>Unresolved targets</dt><dd>{g.unresolved_targets}</dd></div>
              <div><dt>Duplicate titles</dt><dd>{g.duplicate_titles.length}</dd></div>
            </dl>
            <h2 className="sub">Checks</h2>
            <ul className="checks">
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
            <div className="columns three">
              <div>
                <h2 className="sub">Notes by type</h2>
                <table>
                  <tbody>
                    {g.by_label.map((r) => (
                      <tr key={r.label}><td><span className={`label-mark label-${r.label.toLowerCase()}`} aria-hidden="true" />{r.label}</td><td className="num">{r.notes}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div>
                <h2 className="sub">Notes by subtype</h2>
                <table>
                  <tbody>
                    {g.by_subtype.map((r) => (
                      <tr key={`${r.label}/${r.subtype}`}><td>{r.label}</td><td>{r.subtype}</td><td className="num">{r.notes}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div>
                <h2 className="sub">Edges by type</h2>
                <table>
                  <tbody>
                    {g.edges_by_type.map((r) => (
                      <tr key={r.type}><td>{r.type}</td><td className="num">{r.edges}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            <h2 className="sub">Duplicate titles</h2>
            {g.duplicate_titles.length === 0 ? (
              <p className="muted">None: every title is unique.</p>
            ) : (
              <ul>
                {g.duplicate_titles.map((d) => (
                  <li key={d.title_key} className="inline-list">
                    {d.paths.map((p) => <NoteLink key={p} path={p} />)}
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </QueryState>
    </section>
  );
}
