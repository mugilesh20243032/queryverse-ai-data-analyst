import { useMemo, useState } from "react";
import {
  flexRender, getCoreRowModel, getFilteredRowModel, getPaginationRowModel, getSortedRowModel, useReactTable,
  type ColumnDef, type SortingState,
} from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight, Search } from "lucide-react";
import { cx } from "../shared";
import { fmtFull } from "../lib/chartData";
import { useUi } from "../lib/store";
import type { Cell } from "../types/api";

const NUM = new Set(["int", "float", "numeric"]);

/** Result grid: sort, filter, paginate, resize columns. Works on the real rows (capped at the server's row limit). */
export function DataGrid({ columns, types, rows, caption = "Query result" }: { columns: string[]; types: string[]; rows: Cell[][]; caption?: string }) {
  const pageSize = useUi((s) => s.pageSize);
  const [sorting, setSorting] = useState<SortingState>([]);
  const [filter, setFilter] = useState("");
  const defs = useMemo<ColumnDef<Cell[]>[]>(() => columns.map((c, i) => ({
    id: `${i}:${c}`, header: c.replaceAll("_", " "), accessorFn: (r) => r[i], size: NUM.has(types[i]) ? 130 : 200, minSize: 70,
    cell: (ctx) => fmtFull(ctx.getValue() as Cell),
    sortingFn: NUM.has(types[i]) ? "basic" : "alphanumeric",
    meta: { numeric: NUM.has(types[i]) },
  })), [columns, types]);
  const table = useReactTable({
    data: rows, columns: defs, state: { sorting, globalFilter: filter }, onSortingChange: setSorting, onGlobalFilterChange: setFilter,
    getCoreRowModel: getCoreRowModel(), getSortedRowModel: getSortedRowModel(), getFilteredRowModel: getFilteredRowModel(),
    getPaginationRowModel: getPaginationRowModel(), columnResizeMode: "onChange", initialState: { pagination: { pageSize } },
    globalFilterFn: (row, _id, v) => row.original.some((x) => String(x ?? "").toLowerCase().includes(String(v).toLowerCase())),
  });
  const filtered = table.getFilteredRowModel().rows.length;
  const { pageIndex } = table.getState().pagination;
  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex flex-wrap items-center gap-3 border-b hairline px-3 py-2">
        <label className="relative">
          <span className="sr-only">Filter rows</span>
          <Search className="pointer-events-none absolute left-2.5 top-2 h-4 w-4 text-faint" />
          <input value={filter} onChange={(e) => { setFilter(e.target.value); table.setPageIndex(0); }} placeholder="Filter rows…"
            className="ring-focus h-8 w-52 rounded-md border hairline bg-bg/60 pl-8 pr-2 text-xs text-ink placeholder:text-faint" />
        </label>
        <span className="text-xs text-faint">{filter ? `${filtered} of ${rows.length}` : rows.length} row{rows.length === 1 ? "" : "s"}</span>
      </div>
      <div className="min-h-0 flex-1 overflow-auto">
        <table className="w-full border-separate border-spacing-0 text-sm" style={{ minWidth: table.getTotalSize() }} aria-label={caption}>
          <thead className="sticky top-0 z-10 bg-[#0d1626]">
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id}>
                {hg.headers.map((h) => {
                  const numeric = (h.column.columnDef.meta as { numeric?: boolean } | undefined)?.numeric;
                  const dir = h.column.getIsSorted();
                  return (
                    <th key={h.id} style={{ width: h.getSize() }} aria-sort={dir === "asc" ? "ascending" : dir === "desc" ? "descending" : "none"}
                      className={cx("group relative select-none border-b hairline px-3 py-2 text-2xs font-semibold uppercase tracking-wide text-muted", numeric ? "text-right" : "text-left")}>
                      <button type="button" onClick={h.column.getToggleSortingHandler()} className={cx("ring-focus inline-flex items-center gap-1 rounded hover:text-ink", numeric && "flex-row-reverse")}>
                        {flexRender(h.column.columnDef.header, h.getContext())}
                        {dir === "asc" ? <ArrowUp className="h-3 w-3 text-accent" /> : dir === "desc" ? <ArrowDown className="h-3 w-3 text-accent" /> : <ArrowUpDown className="h-3 w-3 opacity-0 group-hover:opacity-60" />}
                      </button>
                      <span role="separator" aria-orientation="vertical" aria-label={`Resize ${String(h.column.columnDef.header)}`} onMouseDown={h.getResizeHandler()} onTouchStart={h.getResizeHandler()}
                        className={cx("absolute right-0 top-1.5 h-[calc(100%-12px)] w-1 cursor-col-resize rounded bg-line opacity-0 group-hover:opacity-100", h.column.getIsResizing() && "bg-accent opacity-100")} />
                    </th>
                  );
                })}
              </tr>
            ))}
          </thead>
          <tbody>
            {table.getRowModel().rows.map((r) => (
              <tr key={r.id} className="transition-colors hover:bg-accent/[0.06]">
                {r.getVisibleCells().map((c) => {
                  const numeric = (c.column.columnDef.meta as { numeric?: boolean } | undefined)?.numeric;
                  return (
                    <td key={c.id} style={{ width: c.column.getSize(), maxWidth: c.column.getSize() }}
                      className={cx("truncate border-b border-line/40 px-3 py-2", numeric ? "text-right font-mono text-[12.5px] tabular-nums" : "text-ink/90")}>
                      {flexRender(c.column.columnDef.cell, c.getContext())}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
        {!table.getRowModel().rows.length && <p className="p-6 text-center text-sm text-muted">{rows.length ? "No rows match the filter." : "The query returned no rows."}</p>}
      </div>
      {table.getPageCount() > 1 && (
        <div className="flex items-center justify-between border-t hairline px-3 py-2 text-xs text-muted">
          <span>Page {pageIndex + 1} of {table.getPageCount()}</span>
          <div className="flex gap-1">
            <button type="button" aria-label="Previous page" disabled={!table.getCanPreviousPage()} onClick={() => table.previousPage()} className="ring-focus rounded-md p-1.5 hover:bg-surface-2 disabled:opacity-30"><ChevronLeft className="h-4 w-4" /></button>
            <button type="button" aria-label="Next page" disabled={!table.getCanNextPage()} onClick={() => table.nextPage()} className="ring-focus rounded-md p-1.5 hover:bg-surface-2 disabled:opacity-30"><ChevronRight className="h-4 w-4" /></button>
          </div>
        </div>
      )}
    </div>
  );
}
