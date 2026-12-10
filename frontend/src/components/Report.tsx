import { useState } from "react";
import { AlertTriangle, Calculator, CheckCircle2, CircleDashed, Download, Loader2, XCircle } from "lucide-react";
import { CodeBlock, cx } from "../shared";
import type { AgentEvent, Analysis, Insight, Report, Section } from "../types/api";
import { ChartView } from "./Chart";

/** Insights computed in code: each says how it was calculated (hover), caveats are marked. */
export function InsightList({ items, title = "Computed insights" }: { items: Insight[] | undefined; title?: string }) {
  if (!items?.length) return null;
  return (
    <div data-testid="insights">
      <p className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-muted"><Calculator className="h-3.5 w-3.5" />{title}</p>
      <ul className="space-y-1.5 text-sm">
        {items.map((i, k) => (
          <li key={k} title={`How: ${i.how}`} className={cx("flex items-start gap-2 rounded-lg border px-2.5 py-1.5",
            i.caveat ? "border-warn/30 bg-warn/10" : "border-line/60 bg-surface/40")}>
            {i.caveat ? <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warn" /> : <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ok" />}
            <span className="min-w-0 flex-1">{i.text}</span>
            <span className="shrink-0 rounded border border-line px-1 text-[10px] uppercase tracking-wide text-faint">computed</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

const anchor = (a: Analysis, n: number) => `angle-${a.id}-${n}`;

/** A section as an Analysis, so the normal chart (with its switcher and reason) can draw it. */
function asAnalysis(a: Analysis, s: Section, n: number): Analysis {
  return { ...a, id: `${a.id}-angle-${n}`, mode: "question", columns: s.columns ?? [], column_types: s.types ?? [], rows: s.rows ?? [],
    row_count: s.row_count ?? 0, truncated: !!s.truncated, chart: s.chart ?? null, question: s.question, standalone_question: s.question };
}

function StatusIcon({ status }: { status: Section["status"] | "running" | "waiting" }) {
  if (status === "completed") return <CheckCircle2 className="h-4 w-4 text-ok" />;
  if (status === "running") return <Loader2 className="h-4 w-4 animate-spin text-cyan" />;
  if (status === "waiting") return <CircleDashed className="h-4 w-4 text-faint" />;
  return <XCircle className="h-4 w-4 text-warn" />;
}

function AngleCard({ a, s, n }: { a: Analysis; s: Section; n: number }) {
  const [sql, setSql] = useState(false);
  const ok = s.status === "completed";
  return (
    <section id={anchor(a, n)} aria-label={`Angle ${n}: ${s.question}`} className="scroll-mt-4 rounded-xl border border-line bg-surface/40 p-3">
      <header className="mb-2 flex items-start gap-2">
        <span className="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full bg-accent/20 text-[11px] font-bold text-accent">{n}</span>
        <div className="min-w-0 flex-1">
          <h4 className="text-sm font-semibold">{s.question}</h4>
          {s.purpose && <p className="text-xs text-muted">{s.purpose}</p>}
        </div>
        <StatusIcon status={s.status} />
      </header>
      {ok ? (
        <div className="space-y-3">
          {s.summary && <p className="text-sm leading-6">{s.summary}</p>}
          <InsightList items={s.insights} title="Computed for this angle" />
          {s.chart && !!s.rows?.length && <ChartView a={asAnalysis(a, s, n)} persist={false} />}
          {s.sql && (
            <div>
              <button type="button" className="text-xs text-accent hover:underline" aria-expanded={sql} onClick={() => setSql(!sql)}>
                {sql ? "Hide" : "Show"} the SQL for this angle
              </button>
              {sql && <div className="mt-2"><CodeBlock code={s.sql} language="sql" title={`Angle ${n}`} /></div>}
            </div>
          )}
        </div>
      ) : <p className="text-sm text-muted">No confirmed result: {s.error ?? s.status}</p>}
    </section>
  );
}

export function reportMarkdown(a: Analysis): string {
  const r = a.report;
  if (!r) return "";
  const secs = a.sections ?? [];
  return [
    `# ${a.question}`, "", r.headline, "", "## Findings", "",
    ...r.findings.map((f) => `- ${f.text} _(angle ${f.angle}${f.source === "computed" ? ", computed" : ""})_`),
    ...(r.caveats.length ? ["", "## Caveats", "", ...r.caveats.map((c) => `- ${c}`)] : []),
    "", "## Angles", "",
    ...secs.flatMap((s, i) => [`### ${i + 1}. ${s.question}`, "", s.status === "completed" ? (s.summary ?? "") : `No result: ${s.error ?? s.status}`,
      ...(s.insights ?? []).map((x) => `- ${x.text}`), ...(s.sql ? ["", "```sql", s.sql, "```"] : []), ""]),
    ...(r.next_questions.length ? ["## Next questions", "", ...r.next_questions.map((q) => `- ${q}`)] : []),
  ].join("\n");
}

/** Deep analysis: the headline, findings that point at the angle they rest on, caveats, then every angle with its evidence. */
export function AnalysisReport({ a }: { a: Analysis }) {
  const r = a.report as Report;
  const secs = a.sections ?? [];
  const jump = (n: number) => document.getElementById(anchor(a, n))?.scrollIntoView({ behavior: "smooth", block: "start" });
  const exportMd = () => {
    const url = URL.createObjectURL(new Blob([reportMarkdown(a)], { type: "text/markdown;charset=utf-8" }));
    const link = Object.assign(document.createElement("a"), { href: url, download: "analysis.md" });
    document.body.appendChild(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  return (
    <div className="space-y-4" data-testid="analysis-report">
      <div className="flex items-start justify-between gap-3">
        <p className="text-[15px] leading-7">{r.headline}</p>
        <button type="button" onClick={exportMd} className="inline-flex shrink-0 items-center gap-1.5 rounded-md border border-line px-2 py-1 text-xs text-muted hover:text-ink">
          <Download className="h-3.5 w-3.5" />Markdown
        </button>
      </div>
      {!!r.findings.length && (
        <div>
          <h4 className="mb-1.5 text-xs font-medium text-muted">Findings</h4>
          <ul className="space-y-1.5 text-sm">
            {r.findings.map((f, k) => (
              <li key={k} className="flex items-start gap-2">
                <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-accent" />
                <span className="min-w-0 flex-1">{f.text}</span>
                <button type="button" onClick={() => jump(f.angle)} title={`Evidence: angle ${f.angle}${f.source === "computed" ? " (computed insight)" : ""}`}
                  className="shrink-0 rounded-full border border-accent/40 px-2 py-0.5 text-[11px] text-accent hover:bg-accent/10">angle {f.angle}</button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {!!r.caveats.length && (
        <div role="note" className="rounded-xl border border-warn/30 bg-warn/10 p-3 text-sm">
          <p className="flex items-center gap-2 font-medium text-warn"><AlertTriangle className="h-4 w-4" />Caveats</p>
          <ul className="mt-1 list-disc pl-5 text-muted">{r.caveats.map((c, k) => <li key={k}>{c}</li>)}</ul>
        </div>
      )}
      <p className="text-2xs text-faint">
        {r.headline_source === "computed" ? "Headline built from the computed insights (the model's headline had a number the angles don't support). " : ""}
        Each finding was checked against the angle it cites{r.dropped.length ? `; ${r.dropped.length} unsupported finding${r.dropped.length > 1 ? "s were" : " was"} left out` : ""}.
      </p>
      <div className="space-y-3">{secs.map((s, i) => <AngleCard key={i} a={a} s={s} n={i + 1} />)}</div>
    </div>
  );
}

/** While an analysis runs: the planned angles and which one is being answered (from the server's events). */
export function AnalysisProgress({ nodes, stage }: { nodes: AgentEvent[]; stage: string | null }) {
  const plan = [...nodes].reverse().find((e) => e.node === "plan_analysis" && e.status === "completed") as (AgentEvent & { angles?: string[] }) | undefined;
  const angles = plan?.angles ?? [];
  const state = (n: number) => {
    const last = [...nodes].reverse().find((e) => e.node === "angle" && (e as AgentEvent & { angle?: number }).angle === n);
    return (last?.status ?? "waiting") as Section["status"] | "running" | "waiting";
  };
  const writing = nodes.some((e) => e.node === "write_report" && e.status === "running");
  return (
    <div className="space-y-2 text-sm" data-testid="analysis-progress">
      <p className="text-xs text-muted">{angles.length ? `Deep analysis: ${angles.length} angles, each a separate validated query.` : "Planning the angles of this analysis…"}</p>
      <ol className="space-y-1.5">
        {angles.map((q, i) => (
          <li key={i} className="flex items-center gap-2"><StatusIcon status={state(i + 1)} /><span className="min-w-0 flex-1 truncate">{i + 1}. {q}</span></li>
        ))}
      </ol>
      {writing && <p className="flex items-center gap-2 text-xs text-cyan"><Loader2 className="h-3.5 w-3.5 animate-spin" />Writing the report from the angles…</p>}
      {!angles.length && stage && <p className="text-xs text-faint">{stage}</p>}
    </div>
  );
}
