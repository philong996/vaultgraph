import { type ReactNode, useMemo } from "react";
import { useSearchParams } from "react-router";
import { matchesWords, searchWords } from "../names";

export interface Column<T> {
  key: string;
  label: string;
  value: (row: T) => string | number | null | undefined; // for sorting and filtering
  render?: (row: T) => ReactNode;
  numeric?: boolean;
  filterText?: (row: T) => string; // more text the filter box matches, not shown
  filterable?: boolean; // matched by the filter box; default: text columns
  nowrap?: boolean; // short values such as a subtype
  sortable?: boolean; // default true; false for a column of actions, such as a link
}

interface Props<T> {
  rows: T[];
  columns: Column<T>[];
  rowKey: (row: T) => string;
  id?: string; // prefix for the URL parameters, when a page has several tables
  controls?: ReactNode; // toggles beside the filter box
  empty?: string;
  caption?: string;
  pageSize?: number; // show this many rows per page, with the page in the URL; default: every row
}

// Every feature table: sort by a column, filter by text, a row count, and pages when asked;
// sort, filter, and page live in the URL.
export function DataTable<T>({ rows, columns, rowKey, id = "", controls, empty = "Nothing here.", caption, pageSize }: Props<T>) {
  const [params, setParams] = useSearchParams();
  const p = (name: string) => (id ? `${id}.${name}` : name);
  const sort = params.get(p("sort")) ?? "";
  const dir = params.get(p("dir")) === "desc" ? "desc" : "asc";
  const q = params.get(p("q")) ?? "";

  const update = (changes: Record<string, string | null>) => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        for (const [k, v] of Object.entries(changes)) {
          if (v === null || v === "") next.delete(p(k));
          else next.set(p(k), v);
        }
        // A new filter or sort starts again at the first page.
        if (!("page" in changes)) next.delete(p("page"));
        return next;
      },
      { replace: true },
    );
  };

  const shown = useMemo(() => {
    // Every word of the filter, in any order and with or without accents, across the text columns.
    const words = searchWords(q);
    const filterCols = columns.filter((c) => c.filterable ?? !c.numeric);
    let out = words.length
      ? rows.filter((r) => matchesWords(filterCols.map((c) => `${c.value(r) ?? ""} ${c.filterText?.(r) ?? ""}`).join(" "), words))
      : rows.slice();
    const col = columns.find((c) => c.key === sort);
    if (col) {
      out = out.sort((a, b) => {
        const va = col.value(a);
        const vb = col.value(b);
        const cmp =
          typeof va === "number" && typeof vb === "number"
            ? va - vb
            : String(va ?? "").localeCompare(String(vb ?? ""), undefined, { sensitivity: "base", numeric: true });
        return dir === "desc" ? -cmp : cmp;
      });
    }
    return out;
  }, [rows, columns, q, sort, dir]);

  // Pages: the URL's page, kept within the pages there are (filters can shrink the list).
  const pages = pageSize ? Math.max(1, Math.ceil(shown.length / pageSize)) : 1;
  const page = Math.min(Math.max(1, Number(params.get(p("page"))) || 1), pages);
  const start = pageSize ? (page - 1) * pageSize : 0;
  const visible = pageSize ? shown.slice(start, start + pageSize) : shown;
  const goTo = (n: number) => update({ page: n > 1 ? String(n) : null });

  const toggleSort = (key: string, numeric?: boolean) => {
    if (sort !== key) update({ sort: key, dir: numeric ? "desc" : "asc" });
    else update({ dir: dir === "asc" ? "desc" : "asc" });
  };

  return (
    <div className="data-table">
      <div className="table-controls">
        <input
          type="search"
          className="filter"
          placeholder="Filter"
          aria-label="Filter rows"
          value={q}
          onChange={(e) => update({ q: e.target.value })}
        />
        {controls}
        <span className="row-count" aria-live="polite">
          {shown.length === rows.length ? `${rows.length} rows` : `${shown.length} of ${rows.length}`}
          {pages > 1 ? ` · ${start + 1}–${start + visible.length} shown` : ""}
        </span>
      </div>
      {shown.length === 0 ? (
        <p className="muted empty">{rows.length === 0 ? empty : "No rows match the filter."}</p>
      ) : (
        <table>
          {caption ? <caption className="visually-hidden">{caption}</caption> : null}
          <thead>
            <tr>
              {columns.map((c) => (
                <th
                  key={c.key}
                  className={c.numeric ? "num" : undefined}
                  aria-sort={c.sortable === false ? undefined : sort === c.key ? (dir === "asc" ? "ascending" : "descending") : "none"}
                >
                  {c.sortable === false ? (
                    c.label
                  ) : (
                    <button type="button" onClick={() => toggleSort(c.key, c.numeric)}>
                      {c.label}
                      <span className="sort-mark" aria-hidden="true">
                        {sort === c.key ? (dir === "asc" ? "▲" : "▼") : ""}
                      </span>
                    </button>
                  )}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visible.map((r) => (
              <tr key={rowKey(r)}>
                {columns.map((c) => (
                  <td key={c.key} className={[c.numeric ? "num" : "", c.nowrap ? "nowrap" : ""].join(" ").trim() || undefined}>
                    {c.render ? c.render(r) : (c.value(r) ?? "")}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {pages > 1 ? <Pager page={page} pages={pages} goTo={goTo} /> : null}
    </div>
  );
}

// The page numbers around the current one, the first and last always shown: 1 … 4 5 [6] 7 8 … 66.
export function pageNumbers(page: number, pages: number, around = 2): (number | null)[] {
  const out: (number | null)[] = [];
  for (let n = 1; n <= pages; n++) {
    if (n === 1 || n === pages || Math.abs(n - page) <= around) out.push(n);
    else if (out[out.length - 1] !== null) out.push(null);
  }
  return out;
}

function Pager({ page, pages, goTo }: { page: number; pages: number; goTo: (n: number) => void }) {
  return (
    <nav className="pager" aria-label="Pages">
      <button type="button" onClick={() => goTo(page - 1)} disabled={page === 1}>
        ‹ Previous
      </button>
      {pageNumbers(page, pages).map((n, i) =>
        n === null ? (
          <span key={`gap${i}`} className="muted" aria-hidden="true">
            …
          </span>
        ) : (
          <button
            key={n}
            type="button"
            onClick={() => goTo(n)}
            aria-current={n === page ? "page" : undefined}
            aria-label={`Page ${n}`}
            className={n === page ? "current" : undefined}
          >
            {n}
          </button>
        ),
      )}
      <button type="button" onClick={() => goTo(page + 1)} disabled={page === pages}>
        Next ›
      </button>
    </nav>
  );
}
