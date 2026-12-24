import { type CSSProperties, Fragment, type ReactNode, useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import { Count, Num } from "./Count";
import { matchesWords, searchWords } from "../names";
import { Chevron } from "./Chevron";

export interface Column<T> {
  key: string;
  label: string;
  value: (row: T) => string | number | null | undefined; // for sorting and filtering
  render?: (row: T) => ReactNode;
  numeric?: boolean;
  filterText?: (row: T) => string; // more text the filter box matches, not shown
  filterable?: boolean; // matched by the filter box; default: text columns
  nowrap?: boolean; // short values such as a subtype
  truncate?: boolean; // one line, cut with … to the column's width; the full text in its tooltip
  width?: string; // the column's share of the table, such as "22%"; others share the rest
  cellStyle?: (row: T) => CSSProperties; // a style for the whole cell, such as a shade by value
  sortable?: boolean; // default true; false for a column of actions, such as a link
}

// Rows shown together under a header that collapses them; a group can hold groups.
export interface RowGroup {
  key: string; // unique in the table, nested groups included
  label: ReactNode;
  rows: Set<string>; // the rowKey of every row in it, nested groups included
  groups?: RowGroup[]; // when set, every row is in one of them
  cells?: Record<string, ReactNode>; // what its header shows in the other columns, by column key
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
  groups?: RowGroup[]; // every row is in one; sorting keeps their order, and there are no pages
  unit?: string; // what a group's rows are, for its count: "20 notes"
  onRowClick?: (row: T) => void; // a click on a row, or Enter on it, outside its links and buttons
}

const GROUP_INDENT = 2.6; // rem per level of groups: past the chevron, and in from the header's text

const allKeys = (groups: RowGroup[]): string[] => groups.flatMap((g) => [g.key, ...allKeys(g.groups ?? [])]);

// Every feature table: sort by a column, filter by text, a row count, and pages when asked;
// sort, filter, and page live in the URL.
export function DataTable<T>({ rows, columns, rowKey, id = "", controls, empty = "Nothing here.", caption, pageSize: rowsPerPage, groups, unit = "row", onRowClick }: Props<T>) {
  const [params, setParams] = useSearchParams();
  const pageSize = groups ? undefined : rowsPerPage;
  const [expanded, setExpanded] = useState<Set<string>>(new Set()); // group keys; every group starts collapsed
  const groupKeys = useMemo(() => allKeys(groups ?? []), [groups]);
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

  const toggleGroup = (key: string) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      if (!next.delete(key)) next.add(key);
      return next;
    });

  // Links and buttons in a clickable row keep their own action.
  const own = (target: EventTarget) => target instanceof Element && !!target.closest("a, button, input, select, summary");
  const rowAction = (r: T) =>
    onRowClick
      ? {
          className: "clickable",
          tabIndex: 0,
          onClick: (e: React.MouseEvent) => !own(e.target) && onRowClick(r),
          onKeyDown: (e: React.KeyboardEvent) => {
            if (e.target !== e.currentTarget || (e.key !== "Enter" && e.key !== " ")) return;
            e.preventDefault();
            onRowClick(r);
          },
        }
      : {};
  const renderRow = (r: T, depth = 0) => (
    <tr key={rowKey(r)} {...rowAction(r)}>
      {columns.map((c, i) => (
        <td
          key={c.key}
          className={[c.numeric ? "num" : "", c.nowrap ? "nowrap" : "", c.truncate ? "truncate" : ""].join(" ").trim() || undefined}
          style={{ ...c.cellStyle?.(r), ...(depth && i === 0 ? { paddingLeft: `${0.9 + depth * GROUP_INDENT}rem` } : {}) }}
        >
          {c.render ? c.render(r) : (c.value(r) ?? "")}
        </td>
      ))}
    </tr>
  );

  // Groups with no row left by the filter are not shown.
  const renderGroups = (list: RowGroup[], depth = 0): ReactNode =>
    list.map((g) => {
      const inside = visible.filter((r) => g.rows.has(rowKey(r)));
      if (!inside.length) return null;
      const closed = !expanded.has(g.key);
      const total = `${g.rows.size} ${unit}${g.rows.size === 1 ? "" : "s"}`;
      return (
        <Fragment key={g.key}>
          <tr className="group-row">
            <td style={depth ? { paddingLeft: `${0.9 + depth * GROUP_INDENT}rem` } : undefined}>
              <button type="button" aria-expanded={!closed} onClick={() => toggleGroup(g.key)}>
                <Chevron closed={closed} />
                {g.label}
                <span className="group-count">{inside.length === g.rows.size ? total : `${inside.length} of ${total}`}</span>
              </button>
            </td>
            {columns.slice(1).map((c) => (
              <td key={c.key} className={[c.numeric ? "num" : "", c.nowrap ? "nowrap" : ""].join(" ").trim() || undefined}>
                {g.cells?.[c.key]}
              </td>
            ))}
          </tr>
          {closed ? null : g.groups ? renderGroups(g.groups, depth + 1) : inside.map((r) => renderRow(r, depth + 1))}
        </Fragment>
      );
    });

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
        {groups ? (
          <>
            <button type="button" className="link-button" disabled={!groupKeys.some((k) => expanded.has(k))} onClick={() => setExpanded(new Set())}>
              Collapse all
            </button>
            <button type="button" className="link-button" disabled={groupKeys.every((k) => expanded.has(k))} onClick={() => setExpanded(new Set(groupKeys))}>
              Expand all
            </button>
          </>
        ) : null}
        <span className="row-count" aria-live="polite">
          {shown.length === rows.length ? <Count n={rows.length} one="row" /> : <><Num>{shown.length}</Num> of <Num>{rows.length}</Num></>}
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
                  style={c.width ? { width: c.width } : undefined}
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
          <tbody>{groups ? renderGroups(groups) : visible.map((r) => renderRow(r))}</tbody>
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
