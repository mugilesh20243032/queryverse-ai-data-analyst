import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Badge, CodeBlock, cx, Spinner, useMotionSafe, type Tone } from "../shared";
import type { LiveState } from "../hooks/queries";
import type { AgentStep, Diagnosis } from "../types/api";
import { fmtFull } from "../lib/chartData";

const ACTION_LABEL: Record<string, string> = {
  run_query: "Run query", find_value: "Search the data for a value", distinct_values: "List a column's values",
  column_profile: "Profile a column", describe_table: "Describe a table", sample_rows: "Look at sample rows",
  accept_result: "Accept the result", clarify: "Ask for clarification",
};
const STATUS: Record<string, { tone: Tone; label: string }> = {
  ok: { tone: "ok", label: "ok" }, failed: { tone: "danger", label: "failed" }, blocked: { tone: "danger", label: "blocked" },
  empty: { tone: "warn", label: "no rows: investigating" }, warning: { tone: "warn", label: "warning" },
  confirmed_absent: { tone: "info", label: "no data: confirmed" }, not_found: { tone: "neutral", label: "not found" },
  clarify: { tone: "info", label: "needs clarification" },
};
const NODE_LABEL: Record<string, string> = {
  contextualize: "Reading the conversation…", inspect_schema: "Reading the schema…", plan: "Thinking…", act: "Working on the database…",
  explain_results: "Writing the answer…", revisualize: "Redrawing the chart…",
};
const VERDICT: Record<Diagnosis["verdict"], { tone: Tone; label: string }> = {
  culprit_found: { tone: "warn", label: "found why: retrying with real values" },
  confirmed_absent: { tone: "info", label: "proven: the data isn't there" },
  inconclusive: { tone: "neutral", label: "inconclusive: keep looking" },
};

export function DiagnosisView({ d }: { d: Diagnosis }) {
  return (
    <div className="space-y-2 rounded-md border border-line bg-surface-2/50 p-3 text-xs">
      <div className="flex flex-wrap items-center gap-2"><span className="font-medium">Database check</span><Badge tone={VERDICT[d.verdict].tone}>{VERDICT[d.verdict].label}</Badge></div>
      {d.summary && <p className="text-muted">{d.summary}</p>}
      {!!d.probes.length && (
        <table className="w-full text-left">
          <caption className="sr-only">Diagnostic queries</caption>
          <thead className="text-faint"><tr><th className="py-1 pr-3 font-medium">Check</th><th className="py-1 pr-3 text-right font-medium">Rows</th><th className="py-1 font-medium">Finding</th></tr></thead>
          <tbody className="divide-y divide-line">
            {d.probes.map((p, i) => (
              <tr key={i} className="align-top">
                <td className="py-1 pr-3 font-mono text-[11px]">{p.label}</td>
                <td className={cx("py-1 pr-3 text-right tabular-nums", p.count === 0 && "font-semibold text-warn")}>{p.count === null ? "—" : fmtFull(p.count)}</td>
                <td className="py-1 text-muted">{p.note.replace(/^absent: /, "")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {!!d.suggestions.length && <ul className="list-disc space-y-0.5 pl-4 text-ink">{d.suggestions.map((s, i) => <li key={i}>{s}</li>)}</ul>}
      {!!d.searched.length && <p className="text-faint">Searched: {[...new Set(d.searched)].join(", ")}</p>}
    </div>
  );
}

function StepCard({ s, defaultOpen }: { s: AgentStep; defaultOpen: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  const st = STATUS[s.status] ?? { tone: "neutral" as Tone, label: s.status };
  const args = Object.entries(s.args).filter(([k, v]) => v && k !== "sql" && k !== "message");
  return (
    <li className="relative pl-8">
      <span className={cx("absolute left-0 top-0.5 grid h-6 w-6 place-items-center rounded-full border text-[11px] font-semibold tabular-nums",
        st.tone === "danger" ? "border-danger/40 text-danger" : st.tone === "warn" ? "border-warn/40 text-warn" : "border-line text-muted")}>{s.n}</span>
      <div className="space-y-1.5">
        {s.thought && <p className="text-sm italic text-muted">“{s.thought}”</p>}
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
          className="flex w-full flex-wrap items-center gap-2 text-left text-sm hover:text-accent">
          <span className="font-medium">{ACTION_LABEL[s.action] ?? s.action}</span>
          {args.map(([k, v]) => <code key={k} className="rounded bg-surface-2 px-1.5 py-0.5 text-[11px]">{k}={String(v)}</code>)}
          <Badge tone={st.tone}>{st.label}</Badge>
          {s.duration_ms !== undefined && <span className="text-xs text-faint">{s.duration_ms} ms</span>}
          <span className="ml-auto text-xs text-faint">{open ? "hide" : "details"}</span>
        </button>
        {open && (
          <div className="space-y-2">
            {s.args.sql && <CodeBlock code={s.data.sql || s.args.sql} language="sql" title={s.data.sql ? "Validated query" : "Proposed query"} />}
            {s.data.diagnosis ? <DiagnosisView d={s.data.diagnosis} /> : (
              <pre className="max-h-48 overflow-auto whitespace-pre-wrap rounded-md bg-surface-2/60 p-2 text-xs text-muted">{s.observation}</pre>
            )}
          </div>
        )}
      </div>
    </li>
  );
}

/** The agent's investigation: every step with its reasoning, action, evidence. While running, the current thought streams. */
export function AgentTrace({ steps, live, running, collapsible = false }: { steps: AgentStep[]; live?: LiveState; running: boolean; collapsible?: boolean }) {
  const [shown, setShown] = useState(!collapsible);
  const move = useMotionSafe();
  const thinking = running ? live?.thinking : null;
  const nodeLabel = running && live?.node ? NODE_LABEL[live.node] : running ? "Starting…" : null;
  const queries = steps.filter((s) => s.action === "run_query").length;
  const inspections = steps.filter((s) => s.action !== "run_query" && s.action !== "accept_result" && s.action !== "clarify").length;
  return (
    <section aria-label="Agent investigation" aria-live={running ? "polite" : undefined} className="rounded-lg border border-line bg-surface">
      <header className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5">
        <span className="text-sm font-semibold">Agent investigation</span>
        <span className="text-xs text-muted">{steps.length} step{steps.length === 1 ? "" : "s"} · {queries} quer{queries === 1 ? "y" : "ies"} · {inspections} data inspection{inspections === 1 ? "" : "s"}</span>
        {nodeLabel && <span className="ml-auto inline-flex items-center gap-1.5 text-xs text-accent"><Spinner className="h-3 w-3" />{nodeLabel}</span>}
        {collapsible && !running && (
          <button type="button" className="ml-auto text-xs text-accent hover:underline" aria-expanded={shown} onClick={() => setShown(!shown)}>
            {shown ? "Hide steps" : "Show steps"}
          </button>
        )}
      </header>
      {(shown || running) && (
        <div className="space-y-3 p-4">
          {live?.context && <p className="text-xs text-muted"><span className="font-medium text-ink">Understood as a follow-up:</span> {live.context}</p>}
          <ol className="space-y-4">
            {steps.map((s, i) => <StepCard key={s.n} s={s} defaultOpen={running ? i === steps.length - 1 : !!s.data.diagnosis || s.status === "failed"} />)}
            <AnimatePresence>
              {thinking && (
                <motion.li key={`t${thinking.step}`} className="relative pl-8" initial={move ? { opacity: 0, y: 4 } : false} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
                  <span className="absolute left-0 top-0.5 grid h-6 w-6 place-items-center rounded-full border border-accent/50 text-[11px] font-semibold text-accent">{thinking.step}</span>
                  <p className={cx("text-sm italic text-ink", !thinking.done && "thinking-caret")}>{thinking.text || "…"}</p>
                  {thinking.done && thinking.action && <p className="mt-1 text-xs text-accent">→ {ACTION_LABEL[thinking.action] ?? thinking.action}…</p>}
                </motion.li>
              )}
            </AnimatePresence>
          </ol>
          {running && !thinking && !steps.length && <p className="text-xs text-muted">Waiting for the model…</p>}
        </div>
      )}
    </section>
  );
}
