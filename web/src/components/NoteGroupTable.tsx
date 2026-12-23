import { useMemo, useState } from "react";
import { Chevron } from "./Chevron";
import type { Column } from "./DataTable";
import { LABELS } from "./LabelMark";
import { NoteLink } from "./NoteLink";

// What a row must have to be grouped; a page's own rows can hold more.
export interface GroupedNote {
  path: string;
  title: string;
  label?: string | null;
  subtype?: string | null;
}

interface SubtypeGroup<T> {
  id: string;
  name: string;
  rows: T[];
}

interface TypeGroup<T> {
  id: string;
  name: string;
  count: number;
  subtypes: SubtypeGroup<T>[];
}

const NO_TYPE = "Other";
const NO_SUBTYPE = "no subtype";

// Types in the app's order, subtypes by name with "no subtype" last, rows in the order given.
function groupNotes<T extends GroupedNote>(rows: T[]): TypeGroup<T>[] {
  const typeOf = (r: T) => (r.label && LABELS.includes(r.label) ? r.label : NO_TYPE);
  return [...LABELS, NO_TYPE].flatMap((name) => {
    const mine = rows.filter((r) => typeOf(r) === name);
    if (!mine.length) return [];
    const named = [...new Set(mine.flatMap((r) => r.subtype || []))].sort((a, b) => a.localeCompare(b));
    const subtypes = [...named, null].flatMap((s) => {
      const inside = mine.filter((r) => (r.subtype || null) === s);
      return inside.length ? [{ id: `${name}/${s ?? ""}`, name: s ?? NO_SUBTYPE, rows: inside }] : [];
    });
    return [{ id: name, name, count: mine.length, subtypes }];
  });
}

export interface NoteGroups<T> {
  types: TypeGroup<T>[];
  isOpen: (id: string) => boolean;
  toggle: (id: string) => void;
  anyOpen: boolean; // a subtype shows its notes
  toggleAll: () => void;
}

// Which groups are open. `start`: "types" shows the type and subtype headings only, "all" the
// notes too. A new `resetKey` returns every group to `start`. A page calls this itself to put
// the Expand all button in its panel's header.
export function useNoteGroups<T extends GroupedNote>(rows: T[], start: "types" | "all" = "types", resetKey = ""): NoteGroups<T> {
  const types = useMemo(() => groupNotes(rows), [rows]);
  const [changed, setChanged] = useState<{ key: string; open: Record<string, boolean> }>({ key: resetKey, open: {} });
  const open = changed.key === resetKey ? changed.open : {};
  const isType = (id: string) => !id.includes("/");
  const isOpen = (id: string) => open[id] ?? (isType(id) || start === "all");
  const change = (next: Record<string, boolean>) => setChanged({ key: resetKey, open: { ...open, ...next } });
  const anyOpen = types.some((t) => isOpen(t.id) && t.subtypes.some((s) => isOpen(s.id)));
  return {
    types,
    isOpen,
    anyOpen,
    toggle: (id) => change({ [id]: !isOpen(id) }),
    toggleAll: () => change(Object.fromEntries(types.flatMap((t) => [[t.id, true], ...t.subtypes.map((s) => [s.id, !anyOpen])]))),
  };
}

export function ExpandAll<T>({ groups }: { groups: NoteGroups<T> }) {
  return (
    <button type="button" className="link-button" onClick={groups.toggleAll}>
      {groups.anyOpen ? "Collapse all" : "Expand all"}
    </button>
  );
}

// Notes under their type, then their subtype; an open subtype is a table of the note and the
// caller's columns. Unlike DataTable it keeps nothing in the URL and has no sort or filter box.
export function NoteGroupTable<T extends GroupedNote>({ groups, columns = [] }: { groups: NoteGroups<T>; columns?: Column<T>[] }) {
  return (
    <div className="note-groups">
      {groups.types.map((t) => (
        <section key={t.id} className={`note-type label-${t.name.toLowerCase()}`} aria-label={t.name}>
          <h3 className="note-type-head">
            <button type="button" aria-expanded={groups.isOpen(t.id)} onClick={() => groups.toggle(t.id)}>
              <Chevron closed={!groups.isOpen(t.id)} />
              {t.name} <span className="note-type-count">{t.count}</span>
            </button>
          </h3>
          {groups.isOpen(t.id)
            ? t.subtypes.map((s) => (
                <div key={s.id} className="note-subtype">
                  <h4 className="note-subtype-head">
                    <button type="button" aria-expanded={groups.isOpen(s.id)} onClick={() => groups.toggle(s.id)}>
                      <Chevron closed={!groups.isOpen(s.id)} />
                      {s.name} <span className="group-count">{s.rows.length}</span>
                    </button>
                  </h4>
                  {groups.isOpen(s.id) ? (
                    <table aria-label={`${t.name}, ${s.name}`}>
                      <thead>
                        <tr>
                          <th scope="col">Note</th>
                          {columns.map((c) => <th key={c.key} scope="col" style={{ width: c.width }}>{c.label}</th>)}
                        </tr>
                      </thead>
                      <tbody>
                        {s.rows.map((r) => (
                          <tr key={r.path}>
                            <td><NoteLink path={r.path} showLabel={false} /></td>
                            {columns.map((c) => <td key={c.key} className={c.nowrap ? "nowrap" : undefined}>{c.render ? c.render(r) : (c.value(r) ?? "")}</td>)}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  ) : null}
                </div>
              ))
            : null}
        </section>
      ))}
    </div>
  );
}
