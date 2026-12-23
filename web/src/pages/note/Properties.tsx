import type { S } from "../../api/client";

function Value({ v }: { v: unknown }) {
  if (Array.isArray(v)) return <>{v.join(", ")}</>;
  const s = String(v);
  if (/^https?:\/\//.test(s)) return <a href={s} target="_blank" rel="noreferrer">{s}</a>;
  return <>{s}</>;
}

// What the note's frontmatter says, and its path in the vault: a name and value per line, closed
// until clicked.
export function Properties({ n }: { n: S["NoteDetail"] }) {
  const rows: [string, unknown][] = [
    ...(n.aliases.length ? [["aliases", n.aliases] as [string, unknown]] : []),
    ...Object.entries(n.properties),
    ...(n.tags.length ? [["tags", n.tags] as [string, unknown]] : []),
    ["path", n.path],
  ];
  return (
    <details className="note-properties">
      <summary>Properties <span className="muted">{rows.length}</span></summary>
      <dl>
        {rows.map(([k, v]) => (
          <div key={k}><dt>{k.replace(/_/g, " ")}</dt><dd><Value v={v} /></dd></div>
        ))}
      </dl>
    </details>
  );
}
