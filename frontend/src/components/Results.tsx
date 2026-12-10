import { useState } from "react";
import { Badge, Button, Card, CodeBlock, DataTable, EmptyState, cx, useToast, type Column } from "../shared";
import { useFeedback } from "../hooks/queries";
import { fmtFull } from "../lib/chartData";
import type { Analysis, Cell } from "../types/api";
import { ChartView } from "./Chart";
import { DiagnosisView } from "./AgentTrace";
import { NoticeBanner, SuggestionChips, VerdictBadge, verdictOf } from "./Verdict";
import { AnalysisReport, InsightList } from "./Report";

const human = (c: string) => c.replaceAll("_", " ");

function ResultTable({ a }: { a: Analysis }) {
  const columns: Column<Cell[]>[] = a.columns.map((c, i) => ({
    key: c, header: human(c), cell: (r) => fmtFull(r[i]),
    sortValue: (r) => (typeof r[i] === "number" ? (r[i] as number) : r[i] === null ? null : String(r[i])),
    align: ["int", "float", "numeric"].includes(a.column_types[i]) ? "right" as const : "left" as const,
  }));
  return (
    <Card title={`Result: ${a.row_count} row${a.row_count === 1 ? "" : "s"}`} padded={false}
      actions={a.truncated ? <Badge tone="warn">row limit reached</Badge> : a.query_ms !== null ? <span className="text-xs text-muted">{a.query_ms} ms</span> : null}>
      <div className="max-h-[28rem] overflow-auto">
        <DataTable rows={a.rows} columns={columns} rowKey={(r) => JSON.stringify(r)} caption="Query result"
          empty={<EmptyState title="No matching data" description="The query ran but returned no rows." />} />
      </div>
    </Card>
  );
}

export function SqlPanel({ a }: { a: Analysis }) {
  const [open, setOpen] = useState(false);
  const drafts = a.attempts.filter((x) => x.sql);
  return (
    <Card title="SQL" actions={<Badge tone="ok">validated · read-only</Badge>}>
      <div className="space-y-3">
        {a.explanation && <p className="text-sm">{a.explanation}</p>}
        {a.sql && <CodeBlock code={a.sql} language="sql" title="Executed query" />}
        {!!a.assumptions.length && (
          <div className="text-sm">
            <div className="text-xs font-medium text-muted">Assumptions</div>
            <ul className="mt-1 list-disc space-y-0.5 pl-5 text-muted">{a.assumptions.map((x, i) => <li key={i}>{x}</li>)}</ul>
          </div>
        )}
        {drafts.length > 1 && (
          <div>
            <button type="button" className="text-xs text-accent hover:underline" aria-expanded={open} onClick={() => setOpen(!open)}>
              {open ? "Hide" : "Show"} {drafts.length - 1} earlier attempt{drafts.length > 2 ? "s" : ""}
            </button>
            {open && (
              <ol className="mt-2 space-y-3">
                {drafts.map((d, i) => (
                  <li key={i} className="space-y-1">
                    <div className="flex items-center gap-2 text-xs"><Badge>{d.stage}</Badge>{d.error ? <span className="text-danger">{d.error}</span> : <span className="text-ok">accepted</span>}</div>
                    <CodeBlock code={d.sql} language="sql" title={d.stage} />
                  </li>
                ))}
              </ol>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}

export function FeedbackBar({ a }: { a: Analysis }) {
  const fb = useFeedback(a.id);
  const toast = useToast();
  const give = async (rating: 1 | -1) => {
    try { await fb.mutateAsync({ rating }); toast({ tone: "ok", title: "Thanks for the feedback" }); }
    catch (e) { toast({ tone: "danger", title: "Couldn't save feedback", body: (e as Error).message }); }
  };
  return (
    <div className="flex items-center gap-2 text-sm text-muted">
      <span className="hidden sm:inline">Was this right?</span>
      {([1, -1] as const).map((r) => (
        <Button key={r} size="sm" variant={a.feedback_rating === r ? "primary" : "secondary"} aria-pressed={a.feedback_rating === r}
          loading={fb.isPending && fb.variables?.rating === r} onClick={() => give(r)}>{r === 1 ? "👍 Yes" : "👎 No"}</Button>
      ))}
    </div>
  );
}

export function Results({ a, streamingSummary }: { a: Analysis; streamingSummary?: string | null }) {
  if (a.status === "needs_clarification") {
    const v = verdictOf(a)!;
    return (
      <Card title={v.label}>
        <p className="text-sm">{a.error}</p>
        <p className="mt-2 text-xs text-muted">{v.detail}</p>
        <div className="mt-3"><SuggestionChips a={a} /></div>
      </Card>
    );
  }
  if (a.status === "rejected_unsafe" || a.status === "failed") {
    const blocked = a.status === "rejected_unsafe";
    return (
      <div className="space-y-4">
        <div role="alert" className={cx("rounded-lg border px-4 py-3 text-sm", blocked ? "border-danger/30 bg-danger/5" : "border-warn/30 bg-warn/5")}>
          <p className={cx("font-medium", blocked ? "text-danger" : "text-warn")}>{blocked ? "Blocked before reaching the database" : "No confirmed answer"}</p>
          <p className="mt-0.5 text-muted">{a.error}</p>
        </div>
        {a.investigation && <DiagnosisView d={a.investigation} />}
        {!!a.attempts.length && <SqlPanel a={{ ...a, sql: null }} />}
      </div>
    );
  }
  if (a.status !== "completed") {
    return streamingSummary ? <Card title="Answer"><p className="thinking-caret text-[15px] leading-7">{streamingSummary}</p></Card> : null;
  }
  const absent = a.investigation?.verdict === "confirmed_absent";
  const warnings = a.checks.filter((c) => c.severity === "warning");
  if (a.mode === "analysis" && a.report) {
    return (
      <div className="space-y-4">
        <Card title="Analysis" actions={<div className="flex items-center gap-3"><VerdictBadge a={a} /><FeedbackBar a={a} /></div>}>
          <div className="mb-3 empty:hidden"><NoticeBanner a={a} /></div>
          <AnalysisReport a={a} />
          <div className="mt-4"><SuggestionChips a={a} /></div>
        </Card>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      {a.summary && (
        <Card title={absent ? "No matching data: confirmed by checking the database" : "Answer"} actions={<div className="flex items-center gap-3"><VerdictBadge a={a} /><FeedbackBar a={a} /></div>}>
          <div className="mb-2 empty:hidden"><NoticeBanner a={a} /></div>
          <p className="text-[15px] leading-7">{a.summary}</p>
          {!!a.key_findings.length && <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-muted">{a.key_findings.map((k, i) => <li key={i}>{k}</li>)}</ul>}
          <div className="mt-3 empty:hidden"><InsightList items={a.insights} /></div>
          <p className="mt-3 text-xs text-faint">{a.kind === "revisualize" ? "Re-drawn from the previous answer's data; no new query was run."
            : absent ? "The agent checked each filter against the data before concluding; the evidence is below."
            : a.summary_source === "computed" ? "The model's summary contained a number not in the data, so this summary was computed directly from the result."
            : "Written by the model from the result rows; every number in it was checked against the data."}</p>
        </Card>
      )}
      {absent && a.investigation && <DiagnosisView d={a.investigation} />}
      {!!warnings.length && (
        <div role="note" className="rounded-lg border border-warn/30 bg-warn/5 px-4 py-3 text-sm">
          <p className="font-medium text-warn">Kept despite a data-quality warning</p>
          <ul className="mt-1 list-disc pl-5 text-muted">{warnings.map((w) => <li key={w.code}>{w.message} {w.hint}</li>)}</ul>
        </div>
      )}
      {!absent && <ChartView key={a.id} a={a} />}
      <div className="grid items-start gap-4 2xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        <ResultTable a={a} />
        {a.sql && <SqlPanel a={a} />}
      </div>
    </div>
  );
}
