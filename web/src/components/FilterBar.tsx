import { useSearchParams } from "react-router";
import { type Filter, type FilterDef, options } from "../listFilters";
import { noteName } from "../names";
import { NotePicker } from "./NotePicker";

// One select per filter, with counts among the rows the other filters keep; note
// filters as removable chips; "Clear filters". Every filter is a URL parameter.
export function FilterBar<Row>({ defs, rows, f }: { defs: FilterDef<Row>[]; rows: Row[]; f: Filter }) {
  const [, setParams] = useSearchParams();
  const set = (key: string, value: string) =>
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      if (value) next.set(key, value);
      else next.delete(key);
      // A subtype belongs to a type: changing the type clears it.
      for (const k of defs.find((d) => d.key === key)?.clears ?? []) next.delete(k);
      next.delete("page"); // the table's page: a new filter starts at the first
      return next;
    });
  const clear = () =>
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      for (const d of defs) next.delete(d.key);
      next.delete("page");
      return next;
    });
  const active = defs.some((d) => f[d.key]);
  const chips = defs.filter((d) => d.kind === "note" && f[d.key]);
  return (
    <div className="filter-bar" role="group" aria-label="Filters">
      {chips.map((d) => (
        <span key={d.key} className="filter-chip">
          <span className="filter-chip-label">{d.label}</span> {noteName(f[d.key]!)}
          <button type="button" aria-label={`Remove ${d.label} filter`} title="Remove" onClick={() => set(d.key, "")}>
            ✕
          </button>
        </span>
      ))}
      {defs
        .filter((d) => d.kind === "note" && d.pick && !f[d.key])
        .map((d) => (
          <NotePicker key={d.key} label={d.label} notes={options(defs, rows, f, d.key)} onPick={(path) => set(d.key, path)} />
        ))}
      {defs
        .filter((d) => d.kind !== "note" && !d.hidden)
        .map((d) => {
          const opts = d.kind === "value" ? options(defs, rows, f, d.key) : [];
          const show = d.show ?? ((v: string) => v);
          const current = f[d.key];
          if (d.search)
            return current ? (
              <span key={d.key} className="filter-chip">
                <span className="filter-chip-label">{d.label}</span> {show(current)}
                <button type="button" aria-label={`Remove ${d.label} filter`} title="Remove" onClick={() => set(d.key, "")}>
                  ✕
                </button>
              </span>
            ) : (
              <NotePicker
                key={d.key}
                label={d.label}
                notes={opts}
                onPick={(v) => set(d.key, v)}
                name={show}
                browse
                none="Nothing in the list matches."
              />
            );
          return (
            <label key={d.key} className={`filter-field${current ? " on" : ""}`}>
              <span>{d.label}</span>
              <select value={current ?? ""} onChange={(e) => set(d.key, e.target.value)}>
                <option value="">Any</option>
                {d.kind === "yesno" ? (
                  <>
                    <option value="yes">Yes</option>
                    <option value="no">No</option>
                  </>
                ) : (
                  opts.map(([v, n]) => (
                    <option key={v} value={v}>
                      {show(v)} ({n})
                    </option>
                  ))
                )}
                {/* Keep a value from the URL selectable even when no row has it. */}
                {d.kind === "value" && current && !opts.some(([v]) => v === current) ? (
                  <option value={current}>{show(current)} (0)</option>
                ) : null}
              </select>
            </label>
          );
        })}
      {active ? (
        <button type="button" className="link-button" onClick={clear}>
          Clear filters
        </button>
      ) : null}
    </div>
  );
}
