import type { S } from "../../api/client";
import type { Column } from "../../components/DataTable";
import { ExpandAll, NoteGroupTable, useNoteGroups } from "../../components/NoteGroupTable";
import { Panel } from "../../components/Panel";
import { plain } from "../../names";
import { inFilter, type MapFilter } from "./mapFilter";

type LinkedNote = S["LinkedNote"];
type Place = S["NotePlace"];

const ARROW: Record<S["LinkedRelation"]["direction"], string> = { out: "→", in: "←", both: "↔" };
const WRITTEN: Record<S["LinkedRelation"]["direction"], string> = {
  out: "written in this note", in: "written in the other note", both: "written in both notes",
};

// Where a linked note is, as seen from this note's own place.
export function placeText(place: Place | null | undefined, own: Place | null | undefined): string {
  if (!place) return "no topic";
  if (place.topic.key !== own?.topic.key) return [place.topic.label, place.subtopic?.label].filter(Boolean).join(" › ");
  if (!place.subtopic) return "Same topic";
  return place.subtopic.key === own.subtopic?.key ? "Same subtopic" : place.subtopic.label;
}

// The headings a link is under, named as on the Edges page.
const where = (n: LinkedNote): string =>
  [...new Set(n.sections.map((s) => (s.startsWith("frontmatter") ? "frontmatter" : s || "top of note")))].join(" · ");

const columns = (own: Place | null | undefined): Column<LinkedNote>[] => [
  {
    key: "relation", label: "Relation", width: "19%",
    value: (n) => n.relations.map((r) => r.name).join(", "),
    render: (n) =>
      n.relations.map((r) => (
        <div key={r.name} className={`relation-name kind-${r.kind}`} title={WRITTEN[r.direction]}>
          {ARROW[r.direction]} {r.name}
        </div>
      )),
  },
  {
    key: "topic", label: "Topic", width: "24%",
    value: (n) => placeText(n.place, own),
    render: (n) => {
      const text = placeText(n.place, own);
      return <span className={/^(Same|no) /.test(text) ? "muted" : undefined}>{text}</span>;
    },
  },
  { key: "where", label: "Where", width: "16%", value: where, render: (n) => <span className="muted">{where(n)}</span> },
];

// Each linked note once, by type and subtype, narrowed to a place picked on the map; then the
// links to notes not written yet. `wanted(target)`: how many notes link to one of those.
export function LinkedNotesPanel({
  linked, unresolved, wanted, filter, onClear,
}: {
  linked: S["LinkedNotes"];
  unresolved: string[];
  wanted: (target: string) => number | undefined;
  filter: MapFilter | null;
  onClear: () => void;
}) {
  const all = linked.notes;
  const rows = filter ? all.filter((n) => inFilter(n, filter)) : all;
  const groups = useNoteGroups(rows, filter ? "all" : "types", filter ? `${filter.topic}|${filter.subtopic}` : "");
  if (!all.length && !unresolved.length) return null;
  return (
    <Panel
      title="Linked notes"
      count={filter ? `${rows.length} of ${all.length}` : all.length}
      flush
      actions={
        <>
          {filter ? (
            <span className="filter-chip">
              {filter.name}
              <button type="button" aria-label={`Clear the filter ${filter.name}`} onClick={onClear}>✕</button>
            </span>
          ) : null}
          {rows.length ? <ExpandAll groups={groups} /> : null}
        </>
      }
    >
      <NoteGroupTable groups={groups} columns={columns(linked.topic)} />
      {unresolved.length ? (
        <section className="not-written" aria-label="Not written yet">
          <h3>Not written yet</h3>
          <div className="compass-chips">
            {[...unresolved].sort((a, b) => plain(a).localeCompare(plain(b))).map((t) => {
              const n = wanted(t);
              return (
                <span key={t} className="compass-chip is-missing">
                  <span>{t}</span>
                  {n && n > 1 ? <span className="compass-chip-subtype">wanted by {n} notes</span> : null}
                </span>
              );
            })}
          </div>
        </section>
      ) : null}
    </Panel>
  );
}
