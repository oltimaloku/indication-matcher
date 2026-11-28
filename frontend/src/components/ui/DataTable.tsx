"use client";

import { Fragment, useMemo, useState, type KeyboardEvent, type ReactNode } from "react";
import { cx } from "./cx";

export interface DataColumn<Row> {
  key: string;
  header: string;
  /** Numeric columns are right-aligned in mono tabular figures. */
  numeric?: boolean;
  align?: "left" | "right" | "center";
  /** Cell content. Defaults to `String(row[key])`. */
  render?: (row: Row) => ReactNode;
  /** Value used to sort. Setting it makes the column sortable. */
  sortValue?: (row: Row) => number | string;
  /** CSS width, e.g. "8rem". */
  width?: string;
}

export interface DataTableProps<Row> {
  columns: DataColumn<Row>[];
  rows: Row[];
  getRowId: (row: Row) => string;
  /** Accessible caption. Visually hidden unless `showCaption`. */
  caption: string;
  showCaption?: boolean;
  /** Single-row selection, e.g. to open the buyer in the inspector. */
  selectedId?: string | null;
  onSelect?: (id: string, row: Row) => void;
  /** compact: 8px cell padding, 14px text, for the desk. comfortable: Clarity's 24px padding, 16px text (73px rows). */
  density?: "compact" | "comfortable";
  /** Max height of the scroll area; the header sticks inside it. */
  maxHeight?: string;
  emptyText?: string;
  /** Optional full-width row under a row, e.g. a question about that buyer. Return null for none. */
  renderRowDetail?: (row: Row) => ReactNode;
  className?: string;
}

type SortState = { key: string; dir: "asc" | "desc" } | null;

/**
 * Clarity table: onyx header with 12px mono uppercase labels, hairline row
 * rules (#909090), mono tabular numerals right-aligned, no zebra, no shadow.
 */
export function DataTable<Row>({
  columns,
  rows,
  getRowId,
  caption,
  showCaption = false,
  selectedId,
  onSelect,
  density = "compact",
  maxHeight,
  emptyText = "No rows.",
  renderRowDetail,
  className,
}: DataTableProps<Row>) {
  const [sort, setSort] = useState<SortState>(null);

  const sorted = useMemo(() => {
    if (!sort) return rows;
    const col = columns.find((c) => c.key === sort.key);
    if (!col?.sortValue) return rows;
    const get = col.sortValue;
    const copy = [...rows];
    copy.sort((a, b) => {
      const va = get(a);
      const vb = get(b);
      const cmp = typeof va === "number" && typeof vb === "number" ? va - vb : String(va).localeCompare(String(vb));
      return sort.dir === "asc" ? cmp : -cmp;
    });
    return copy;
  }, [rows, columns, sort]);

  function toggleSort(key: string) {
    setSort((s) =>
      s?.key !== key ? { key, dir: "desc" } : s.dir === "desc" ? { key, dir: "asc" } : null,
    );
  }

  function onRowKey(e: KeyboardEvent<HTMLTableRowElement>, id: string, row: Row) {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onSelect?.(id, row);
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      // Skip detail rows: move to the next row that is itself a data row.
      let next = (e.key === "ArrowDown" ? e.currentTarget.nextElementSibling : e.currentTarget.previousElementSibling) as HTMLElement | null;
      while (next && !next.hasAttribute("data-row")) {
        next = (e.key === "ArrowDown" ? next.nextElementSibling : next.previousElementSibling) as HTMLElement | null;
      }
      next?.focus();
    }
  }

  const cellPad = density === "compact" ? "px-3 py-2" : "px-3 py-6";
  const cellText = density === "compact" ? "text-body" : "text-data";
  const selectable = Boolean(onSelect);

  return (
    <div
      className={cx("overflow-auto border-x border-b border-zinc bg-background", className)}
      style={maxHeight ? { maxHeight } : undefined}
    >
      <table className="w-full border-separate border-spacing-0 text-foreground">
        <caption className={showCaption ? "pb-2 text-left font-mono text-label uppercase" : "sr-only"}>
          {caption}
        </caption>
        <thead>
          <tr>
            {columns.map((col, ci) => {
              const align = col.align ?? (col.numeric ? "right" : "left");
              const active = sort?.key === col.key;
              const ariaSort = active ? (sort!.dir === "asc" ? "ascending" : "descending") : col.sortValue ? "none" : undefined;
              return (
                <th
                  key={col.key}
                  scope="col"
                  aria-sort={ariaSort}
                  style={col.width ? { width: col.width } : undefined}
                  className={cx(
                    "sticky top-0 z-[1] bg-inverse py-3 font-mono text-label font-medium whitespace-nowrap text-inverse-fg uppercase has-focus-visible:outline-3 has-focus-visible:-outline-offset-3 has-focus-visible:outline-focus-ring",
                    ci === 0 ? "pr-2 pl-5" : "px-2",
                    align === "right" ? "text-right" : align === "center" ? "text-center" : "text-left",
                  )}
                >
                  {col.sortValue ? (
                    <button
                      type="button"
                      onClick={() => toggleSort(col.key)}
                      className="inline-flex cursor-pointer items-center gap-1 uppercase hover:text-zinc focus-visible:outline-none"
                    >
                      {col.header}
                      <span aria-hidden="true" className="w-2 text-[0.625rem]">
                        {active ? (sort!.dir === "asc" ? "▲" : "▼") : "↕"}
                      </span>
                    </button>
                  ) : (
                    col.header
                  )}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {sorted.length === 0 ? (
            <tr>
              <td colSpan={columns.length} className={cx(cellPad, "text-muted-fg")}>
                {emptyText}
              </td>
            </tr>
          ) : (
            sorted.map((row) => {
              const id = getRowId(row);
              const selected = selectable && id === selectedId;
              const detail = renderRowDetail?.(row);
              return (
                <Fragment key={id}>
                <tr
                  data-row=""
                  aria-current={selected ? "true" : undefined}
                  tabIndex={selectable ? 0 : undefined}
                  onClick={selectable ? () => onSelect?.(id, row) : undefined}
                  onKeyDown={selectable ? (e) => onRowKey(e, id, row) : undefined}
                  className={cx(
                    "group/row outline-offset-[-2px]",
                    selectable && "cursor-pointer",
                    selected ? "bg-platinum" : "hover:bg-platinum",
                  )}
                >
                  {columns.map((col, ci) => {
                    const align = col.align ?? (col.numeric ? "right" : "left");
                    const content = col.render
                      ? col.render(row)
                      : String((row as Record<string, unknown>)[col.key] ?? "—");
                    return (
                      <td
                        key={col.key}
                        className={cx(
                          "border-b border-rule align-middle",
                          cellPad,
                          ci === 0 && "border-l-2 pl-[1.125rem]",
                          ci === 0 && (selected ? "border-l-onyx" : "border-l-transparent"),
                          col.numeric ? "font-mono font-medium whitespace-nowrap tabular" : "font-medium",
                          cellText,
                          align === "right" ? "text-right" : align === "center" ? "text-center" : "text-left",
                        )}
                      >
                        {content}
                      </td>
                    );
                  })}
                </tr>
                {detail ? (
                  <tr>
                    <td colSpan={columns.length} className="border-b border-rule bg-background px-5 py-3">
                      {detail}
                    </td>
                  </tr>
                ) : null}
                </Fragment>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
}
