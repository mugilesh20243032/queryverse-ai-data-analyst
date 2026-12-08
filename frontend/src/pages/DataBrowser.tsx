import { useMemo, useState, type FormEvent } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Box, ChevronLeft, ChevronRight, KeyRound, Link2, Search, Sheet, Table2, X } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { cx, ErrorState } from "../shared";
import { useCurrentDataset, useSchema } from "../hooks/queries";
import { fmtFull } from "../lib/chartData";
import { buildModel, rowsLabel } from "../lib/schema";
import { api } from "../services/api";
import type { Cell, ValueSearch } from "../types/api";
import { Btn, Empty, GlassCard, PageHead } from "../ui/kit";

const NUM = new Set(["int", "float", "numeric"]);
/** Identifiers stay raw (17850, not 17,850); timestamps read as "2010-12-01 08:26"; other numbers get separators. */
const show = (col: string, v: Cell) => {
  if (typeof v === "number" && (col.endsWith("_id") || col.endsWith("_no"))) return String(v);
  if (typeof v === "string" && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(v)) return v.replace("T", " ").slice(0, 16);
  return fmtFull(v);
};
const LIMIT = 50;

/** "Which tables contain this value?" Uses the same read-only search the agent uses. */
function ValueFinder({ onOpen, dataset }: { onOpen: (table: string, column: string, value: string) => void; dataset: string }) {
  const [text, setText] = useState("");
  const [query, setQuery] = useState<string | null>(null);
  const res = useQuery({ queryKey: ["search", dataset, query], queryFn: () => api.search(query!, undefined, undefined, dataset), enabled: !!query, staleTime: 60_000 });
  const submit = (e: FormEvent) => { e.preventDefault(); if (text.trim()) setQuery(text.trim()); };
  const r: ValueSearch | undefined = res.data;
  return (
    <GlassCard padded={false} className="mb-4">
      <form onSubmit={submit} className="flex flex-wrap items-center gap-2 p-3">
        <label className="relative min-w-[240px] flex-1">
          <span className="sr-only">Find a value in any table</span>
          <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-faint" />
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Find a value in any table: a country, product, invoice or customer id…"
            className="ring-focus h-10 w-full rounded-lg border hairline bg-bg/60 pl-9 pr-3 text-sm text-ink placeholder:text-faint" />
        </label>
        <Btn type="submit" variant="primary" loading={res.isFetching} disabled={!text.trim()}>Find tables</Btn>
        {query && <Btn type="button" variant="ghost" icon={<X className="h-4 w-4" />} onClick={() => { setQuery(null); setText(""); }}>Clear</Btn>}
      </form>
      <AnimatePresence initial={false}>
        {query && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden border-t hairline">
            <div className="p-3" aria-live="polite">
              {res.isError ? <ErrorState compact error={res.error} /> : !r ? <div className="shimmer h-10 rounded-lg bg-surface-2/40" /> : r.found ? (
                <>
                  <p className="mb-2 text-xs text-muted">“{r.value}” found ({r.match} match) in {r.hits.length} column{r.hits.length === 1 ? "" : "s"}. Click a value to open those rows.</p>
                  <ul className="grid gap-2 md:grid-cols-2">
                    {r.hits.map((h) => (
                      <li key={`${h.table}.${h.column}`} className="rounded-lg border hairline bg-surface/50 p-3">
                        <div className="flex items-center gap-2 text-sm"><Table2 className="h-4 w-4 text-accent" /><span className="font-mono">{h.table}</span><span className="text-faint">.</span><span className="font-mono text-cyan">{h.column}</span></div>
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {h.matches.map(([v, n]) => (
                            <button key={String(v)} type="button" onClick={() => onOpen(h.table, h.column, String(v))}
                              className="ring-focus rounded-full border hairline bg-bg/50 px-2.5 py-1 text-xs hover:border-accent/50 hover:text-ink">
                              {String(v)} <span className="text-faint">· {Number(n).toLocaleString()} row{n === 1 ? "" : "s"}</span>
                            </button>
                          ))}
                        </div>
                      </li>
                    ))}
                  </ul>
                </>
              ) : <p className="text-sm text-muted">“{r.value}” isn't in any table. Searched {r.searched.length} text columns ({r.tried.join("; ")}).</p>}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </GlassCard>
  );
}

export default function DataBrowser() {
  const dataset = useCurrentDataset();
  const schema = useSchema(dataset);
  const model = useMemo(() => (schema.data ? buildModel(schema.data) : null), [schema.data]);
  const [params, setParams] = useSearchParams();
  const asked = params.get("table");
  const table = (asked && schema.data?.some((t) => t.name === asked) ? asked : null) ?? schema.data?.find((t) => t.kind === "table")?.name ?? null;
  const fcol = params.get("col") ?? "";
  const fval = params.get("val") ?? "";
  const orderBy = params.get("sort") ?? "";
  const desc = params.get("desc") === "1";
  const offset = Number(params.get("offset") ?? 0) || 0;
  const [draftCol, setDraftCol] = useState(fcol);
  const [draftVal, setDraftVal] = useState(fval);
  const set = (next: Record<string, string | null>) => {
    const p = new URLSearchParams(params);
    Object.entries(next).forEach(([k, v]) => (v === null || v === "" ? p.delete(k) : p.set(k, v)));
    setParams(p, { replace: false });
  };
  const open = (t: string, col = "", val = "") => { setDraftCol(col); setDraftVal(val); set({ table: t, col, val, sort: null, desc: null, offset: null }); };

  const rows = useQuery({
    queryKey: ["rows", dataset, table, orderBy, desc, offset, fcol, fval], enabled: !!table, placeholderData: keepPreviousData,
    queryFn: () => api.tableRows(table!, { dataset, limit: LIMIT, offset, order_by: orderBy || undefined, desc, filter_column: fcol || undefined, filter_value: fval || undefined }),
  });
  const t = schema.data?.find((x) => x.name === table);
  const pk = (t && model?.pk[t.name]) ?? new Set<string>();
  const fk = (t && model?.fk[t.name]) ?? new Map<string, string>();
  const incoming = model && t ? model.edges.filter((e) => e.to === t.name) : [];
  const d = rows.data;
  const sortBy = (c: string) => set({ sort: c, desc: orderBy === c && !desc ? "1" : null, offset: null });

  if (schema.isError) return <ErrorState error={schema.error} onRetry={() => schema.refetch()} />;
  return (
    <div className="mx-auto max-w-[1600px]">
      <PageHead eyebrow="Data Browser" title="Tables, keys and rows" description="Every table and view in the dataset with its primary and foreign keys, and the actual rows. Find which table holds a value, then follow foreign keys between tables. Read-only." />
      <ValueFinder key={dataset} dataset={dataset} onOpen={(tb, c, v) => open(tb, c, v)} />
      <div className="grid gap-4 lg:grid-cols-[280px_minmax(0,1fr)]">
        <GlassCard title="Tables & views" eyebrow={`${schema.data?.length ?? "…"} objects`} padded={false}>
          <ul className="p-1.5" aria-label="Tables">
            {(schema.data ?? []).map((x) => {
              const on = x.name === table;
              const fks = model?.fk[x.name]?.size ?? 0;
              const keys = model?.pk[x.name] ? [...model.pk[x.name]] : [];
              return (
                <li key={x.name}>
                  <button type="button" onClick={() => open(x.name)} aria-current={on ? "true" : undefined}
                    className={cx("ring-focus w-full rounded-lg px-3 py-2.5 text-left transition-colors", on ? "bg-accent/12 ring-1 ring-inset ring-accent/30" : "hover:bg-surface-2/50")}>
                    <div className="flex items-center gap-2">
                      {x.kind === "view" ? <Box className="h-4 w-4 text-violet" /> : <Table2 className="h-4 w-4 text-accent" />}
                      <span className="font-mono text-sm">{x.name}</span>
                      <span className="ml-auto text-2xs text-faint">{x.columns.length} cols</span>
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 pl-6 text-2xs text-faint">
                      {keys.length ? <span className="inline-flex items-center gap-1 text-warn"><KeyRound className="h-3 w-3" />{keys.join(", ")}</span> : <span>{x.kind === "view" ? "view · no key" : "no primary key"}</span>}
                      {fks > 0 && <span className="inline-flex items-center gap-1 text-cyan"><Link2 className="h-3 w-3" />{fks} FK</span>}
                    </div>
                  </button>
                </li>
              );
            })}
          </ul>
        </GlassCard>

        <div className="min-w-0 space-y-4">
          {t ? (
            <GlassCard padded={false}>
              <div className="flex flex-wrap items-start gap-3 border-b hairline p-4">
                <div className="min-w-0 flex-1">
                  <h2 className="font-mono text-lg font-semibold">{t.name} <span className="font-sans text-xs font-normal uppercase tracking-wide text-faint">{t.kind} · {rowsLabel(t.approx_rows)}</span></h2>
                  {t.description && <p className="mt-1 text-sm text-muted">{t.description}</p>}
                </div>
                {model?.inferredPk && <span className="text-2xs text-faint">keys inferred (not reported by the database)</span>}
              </div>
              <div className="flex flex-wrap gap-2 p-4" aria-label="Columns and keys">
                {t.columns.map((c) => {
                  const target = fk.get(c.name);
                  return (
                    <span key={c.name} title={c.description ?? undefined}
                      className={cx("inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs", pk.has(c.name) ? "border-warn/40 bg-warn/10" : target ? "border-cyan/30 bg-cyan/5" : "hairline bg-surface/40")}>
                      {pk.has(c.name) && <KeyRound className="h-3.5 w-3.5 text-warn" aria-label="primary key" />}
                      {target && <Link2 className="h-3.5 w-3.5 text-cyan" aria-label="foreign key" />}
                      <span className="font-mono text-ink">{c.name}</span>
                      <span className="text-faint">{c.type.replace("timestamp without time zone", "timestamp").replace("character varying", "varchar")}</span>
                      {target && <button type="button" onClick={() => open(target.split(".")[0])} className="text-cyan hover:underline">→ {target}</button>}
                    </span>
                  );
                })}
              </div>
              {incoming.length > 0 && (
                <div className="border-t hairline px-4 py-3 text-xs text-muted">
                  Referenced by:{" "}
                  {incoming.map((e, i) => (
                    <span key={i}>{i > 0 && ", "}<button type="button" className="font-mono text-cyan hover:underline" onClick={() => open(e.from)}>{e.from}.{e.fromCol}</button></span>
                  ))}
                </div>
              )}
            </GlassCard>
          ) : <GlassCard><Empty icon={<Sheet className="h-5 w-5" />} title="Pick a table" /></GlassCard>}

          {t && (
            <GlassCard padded={false}>
              <form className="flex flex-wrap items-center gap-2 border-b hairline p-3" onSubmit={(e) => { e.preventDefault(); set({ col: draftCol, val: draftVal, offset: null }); }}>
                <span className="text-xs text-muted">Filter</span>
                <select aria-label="Filter column" value={draftCol} onChange={(e) => setDraftCol(e.target.value)} className="ring-focus h-9 rounded-lg border hairline bg-bg/60 px-2 text-sm text-ink">
                  <option value="">column…</option>{t.columns.map((c) => <option key={c.name} value={c.name}>{c.name}</option>)}
                </select>
                <input aria-label="Filter value" value={draftVal} onChange={(e) => setDraftVal(e.target.value)} placeholder="contains (text) / equals (numbers)"
                  className="ring-focus h-9 w-64 rounded-lg border hairline bg-bg/60 px-3 text-sm text-ink placeholder:text-faint" />
                <Btn size="sm" type="submit" disabled={!draftCol || !draftVal}>Apply</Btn>
                {fcol && <Btn size="sm" type="button" variant="ghost" icon={<X className="h-3.5 w-3.5" />} onClick={() => { setDraftCol(""); setDraftVal(""); set({ col: null, val: null, offset: null }); }}>Clear</Btn>}
                <span className="ml-auto text-xs text-faint">{d ? `${d.total.toLocaleString()} row${d.total === 1 ? "" : "s"}${d.filter ? ` where ${d.filter.column} ~ “${d.filter.value}”` : ""}` : "…"}</span>
              </form>
              {rows.isError ? <div className="p-4"><ErrorState compact error={rows.error} onRetry={() => rows.refetch()} /></div> : (
                <div className={cx("overflow-auto transition-opacity", rows.isFetching && "opacity-70")} style={{ maxHeight: "60vh" }}>
                  <table className="w-full border-separate border-spacing-0 text-sm" aria-label={`Rows of ${t.name}`}>
                    <thead className="sticky top-0 z-10 bg-[#0d1626]">
                      <tr>
                        {(d?.columns ?? t.columns.map((c) => c.name)).map((c, i) => {
                          const sorted = (d?.order_by ?? "") === c;
                          const numeric = NUM.has(d?.types[i] ?? "");
                          return (
                            <th key={c} aria-sort={sorted ? (desc ? "descending" : "ascending") : "none"}
                              className={cx("whitespace-nowrap border-b hairline px-3 py-2 text-2xs font-semibold uppercase tracking-wide text-muted", numeric ? "text-right" : "text-left")}>
                              <button type="button" onClick={() => sortBy(c)} className="ring-focus inline-flex items-center gap-1 rounded hover:text-ink">
                                {pk.has(c) && <KeyRound className="h-3 w-3 text-warn" />}{fk.has(c) && <Link2 className="h-3 w-3 text-cyan" />}{c}
                                {sorted && (desc ? <ArrowDown className="h-3 w-3 text-accent" /> : <ArrowUp className="h-3 w-3 text-accent" />)}
                              </button>
                            </th>
                          );
                        })}
                      </tr>
                    </thead>
                    <tbody>
                      {!d ? <tr><td className="p-4"><div className="shimmer h-24 rounded-lg bg-surface-2/40" /></td></tr>
                        : d.rows.map((r, ri) => (
                          <tr key={ri} className="hover:bg-accent/[0.05]">
                            {r.map((v: Cell, i) => {
                              const c = d.columns[i];
                              const target = fk.get(c);
                              const numeric = NUM.has(d.types[i]);
                              return (
                                <td key={i} className={cx("max-w-[320px] truncate whitespace-nowrap border-b border-line/40 px-3 py-2", numeric && "text-right font-mono text-[12.5px] tabular-nums", pk.has(c) && "text-warn")}>
                                  {target && v !== null ? (
                                    <button type="button" className="text-cyan hover:underline" title={`Open ${target} = ${v}`} onClick={() => open(target.split(".")[0], target.split(".")[1], String(v))}>{show(c, v)}</button>
                                  ) : v === null ? <span className="text-faint">NULL</span> : show(c, v)}
                                </td>
                              );
                            })}
                          </tr>
                        ))}
                    </tbody>
                  </table>
                  {d && !d.rows.length && <p className="p-6 text-center text-sm text-muted">No rows{d.filter ? " match this filter" : ""}.</p>}
                </div>
              )}
              {d && d.total > LIMIT && (
                <div className="flex items-center justify-between border-t hairline px-4 py-2 text-xs text-muted">
                  <span>{(offset + 1).toLocaleString()}–{Math.min(offset + LIMIT, d.total).toLocaleString()} of {d.total.toLocaleString()}</span>
                  <div className="flex gap-1">
                    <button type="button" aria-label="Previous page" disabled={offset === 0} onClick={() => set({ offset: String(Math.max(0, offset - LIMIT)) })} className="ring-focus rounded-md p-1.5 hover:bg-surface-2 disabled:opacity-30"><ChevronLeft className="h-4 w-4" /></button>
                    <button type="button" aria-label="Next page" disabled={offset + LIMIT >= d.total} onClick={() => set({ offset: String(offset + LIMIT) })} className="ring-focus rounded-md p-1.5 hover:bg-surface-2 disabled:opacity-30"><ChevronRight className="h-4 w-4" /></button>
                  </div>
                </div>
              )}
            </GlassCard>
          )}
        </div>
      </div>
    </div>
  );
}
