import type { S } from "../../api/client";
import { Panel } from "../../components/Panel";

function Value({ v }: { v: unknown }) {
  if (Array.isArray(v)) return <>{v.join(", ")}</>;
  const s = String(v);
  if (/^https?:\/\//.test(s)) return <a href={s} target="_blank" rel="noreferrer">{s}</a>;
  return <>{s}</>;
}

// What the note's frontmatter says, its tags aside: those are in the header. Nothing, no panel.
export function PropertiesPanel({ n }: { n: S["NoteDetail"] }) {
  if (!n.aliases.length && !Object.keys(n.properties).length) return null;
  return (
    <Panel title="Properties" flush>
      <dl className="facts properties">
        {n.aliases.length ? <div><dt>Aliases</dt><dd>{n.aliases.join(", ")}</dd></div> : null}
        {Object.entries(n.properties).map(([k, v]) => (
          <div key={k}><dt>{k.replace(/_/g, " ")}</dt><dd><Value v={v} /></dd></div>
        ))}
      </dl>
    </Panel>
  );
}
