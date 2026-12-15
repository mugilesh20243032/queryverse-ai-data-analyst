import { useMemo, useState, type ReactNode } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Braces, Download, Gauge, Table2, BarChart3 } from "lucide-react";
import { CopyButton, cx } from "../shared";
import { toCsv, toRecords } from "../lib/chartData";
import type { Analysis } from "../types/api";
import { ChartView } from "./Chart";
import { DataGrid } from "./DataGrid";

type Tab = "results" | "viz" | "json" | "details";

function download(name: string, text: string, type: string) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Detail({ k, v, mono }: { k: string; v: ReactNode; mono?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-line/40 py-2 text-sm last:border-0">
      <dt className="text-muted">{k}</dt><dd className={cx("text-right text-ink", mono && "font-mono text-xs")}>{v}</dd>
    </div>
  );
}

/** Bottom workbench: results grid, visualisation, raw JSON, execution details. Everything is the analysis's real data. */
export function Workbench({ a }: { a: Analysis }) {
  const [tab, setTab] = useState<Tab>("results");
  const json = useMemo(() => JSON.stringify(toRecords(a.columns, a.rows), null, 2), [a.columns, a.rows]);
  const name = (a.standalone_question || a.question).slice(0, 50).replace(/[^\w]+/g, "-").replace(/^-|-$/g, "") || "result";
  const hasChart = a.status === "completed" && a.rows.length > 0 && a.investigation?.verdict !== "confirmed_absent";
  const tabs: { id: Tab; label: string; icon: typeof Table2; off?: boolean }[] = [
    { id: "results", label: "Results", icon: Table2 }, { id: "viz", label: "Visualization", icon: BarChart3, off: !hasChart },
    { id: "json", label: "JSON", icon: Braces }, { id: "details", label: "Execution Details", icon: Gauge },
  ];
  return (
    <section aria-label="Results workbench" className="glass flex h-full min-h-0 flex-col overflow-hidden rounded-xl">
      <div className="flex items-center gap-1 overflow-x-auto border-b hairline px-2" role="tablist" aria-label="Result views">
        {tabs.map((t) => (
          <button key={t.id} type="button" role="tab" aria-selected={tab === t.id} disabled={t.off} onClick={() => setTab(t.id)}
            className={cx("ring-focus relative flex shrink-0 items-center gap-2 px-3 py-3 text-xs font-medium transition-colors disabled:opacity-35", tab === t.id ? "text-ink" : "text-muted hover:text-ink")}>
            <t.icon className="h-3.5 w-3.5" />{t.label}
            {tab === t.id && <motion.span layoutId="wb-tab" className="absolute inset-x-2 -bottom-px h-0.5 rounded-full bg-gradient-to-r from-accent to-cyan" />}
          </button>
        ))}
        <div className="ml-auto flex shrink-0 items-center gap-2 pl-2">
          <span className="hidden text-2xs text-faint md:inline">{a.row_count} row{a.row_count === 1 ? "" : "s"}{a.truncated ? " (row limit reached)" : ""}{a.query_ms !== null ? ` · ${a.query_ms} ms` : ""}</span>
          <button type="button" onClick={() => download(`${name}.csv`, toCsv(a.columns, a.rows), "text/csv;charset=utf-8")} disabled={!a.rows.length}
            className="ring-focus inline-flex items-center gap-1.5 rounded-md border hairline px-2 py-1 text-2xs text-muted hover:text-ink disabled:opacity-35"><Download className="h-3 w-3" />CSV</button>
        </div>
      </div>
      <div className="min-h-0 flex-1">
        <AnimatePresence mode="wait" initial={false}>
          <motion.div key={tab} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }} className="h-full">
            {tab === "results" && (a.status === "completed" || a.rows.length ? <DataGrid columns={a.columns} types={a.column_types} rows={a.rows} /> : (
              <div className="grid h-full place-items-center p-6 text-center text-sm text-muted">
                {a.status === "rejected_unsafe" ? "Blocked before reaching the database: no query was executed."
                  : a.status === "needs_clarification" ? (a.error_code === "ask_user" ? "Pick what you meant: the question can be read more than one way." : a.error_code === "vague" ? "No query was run: the question is too vague. Pick one of the suggestions." : a.error_code === "not_in_data" ? "No result: the data doesn't hold this information." : "No query was run: the question isn't about this dataset.")
                  : ["queued", "running"].includes(a.status) ? "Results appear here once the query has run." : "No confirmed result for this question."}
              </div>
            ))}
            {tab === "viz" && hasChart && <div className="h-full overflow-auto p-3"><ChartView key={a.id} a={a} table={<DataGrid columns={a.columns} types={a.column_types} rows={a.rows} />} /></div>}
            {tab === "json" && (
              <div className="relative h-full overflow-auto">
                <div className="absolute right-3 top-2"><CopyButton text={json} label="Copy JSON" /></div>
                <pre className="p-4 font-mono text-xs leading-5 text-ink/85">{json}</pre>
              </div>
            )}
            {tab === "details" && (
              <dl className="grid h-full content-start gap-x-8 overflow-auto px-4 py-2 md:grid-cols-2">
                <div>
                  <Detail k="Status" v={a.status.replaceAll("_", " ")} />
                  <Detail k="Rows returned" v={`${a.row_count}${a.truncated ? " (capped)" : ""}`} />
                  <Detail k="Query time" v={a.query_ms !== null ? `${a.query_ms} ms` : "—"} />
                  <Detail k="Total time" v={a.total_ms !== null ? `${(a.total_ms / 1000).toFixed(2)} s` : "—"} />
                  <Detail k="Agent steps" v={a.steps.length} />
                  <Detail k="Query attempts" v={a.attempts.length} />
                </div>
                <div>
                  <Detail k="Model" v={a.model ?? "—"} mono />
                  <Detail k="Tokens (prompt / completion)" v={`${a.prompt_tokens} / ${a.completion_tokens}`} />
                  <Detail k="Tables used" v={a.tables_used.join(", ") || "—"} mono />
                  <Detail k="Summary source" v={a.summary_source ?? "—"} />
                  <Detail k="Kind" v={a.kind.replace("_", " ")} />
                  <Detail k="Trace" v={a.trace_url ? <a className="text-accent hover:underline" href={a.trace_url} target="_blank" rel="noreferrer">Langfuse ↗</a> : "tracing off"} />
                </div>
              </dl>
            )}
          </motion.div>
        </AnimatePresence>
      </div>
    </section>
  );
}
