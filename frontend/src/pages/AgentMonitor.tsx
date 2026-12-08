import { useMemo, useState } from "react";
import { motion } from "framer-motion";
import { Activity, ExternalLink, RefreshCw, ScrollText } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { cx, errorMessage, ErrorState, StatusBadge, useToast } from "../shared";
import { AgentTrace } from "../components/AgentTrace";
import { Pipeline } from "../components/Pipeline";
import { ACTIVE, useAgentEvents, useAnalysis, useRecent } from "../hooks/queries";
import { useEffects } from "../lib/effects";
import { derivePipeline } from "../lib/pipeline";
import { api } from "../services/api";
import type { AgentEvent } from "../types/api";
import { Btn, Empty, GlassCard, PageHead, StatusDot } from "../ui/kit";

const NODE_LABEL: Record<string, string> = { contextualize: "Intent", inspect_schema: "Schema", plan: "Plan / generate", act: "Validate + execute", explain_results: "Explain", revisualize: "Redraw chart", give_up: "Stop" };
const NODE_COLOR: Record<string, string> = { contextualize: "#9875FF", inspect_schema: "#37D5F2", plan: "#398BFF", act: "#34D399", explain_results: "#FBBF24", revisualize: "#FBBF24" };

/** Node runs from real start/finish events, placed on a shared time axis. */
function Timeline({ nodes }: { nodes: AgentEvent[] }) {
  const runs = useMemo(() => {
    const out: { node: string; start: number; end: number; status: string }[] = [];
    const open: Record<string, number> = {};
    for (const e of nodes) {
      if (!e.node || !e.at) continue;
      const t = Date.parse(e.at);
      if (e.status === "running") open[e.node] = t;
      else {
        const start = open[e.node] ?? t - (e.duration_ms ?? 0);
        out.push({ node: e.node, start, end: Math.max(t, start + (e.duration_ms ?? 0)), status: e.status ?? "" });
        delete open[e.node];
      }
    }
    Object.entries(open).forEach(([node, start]) => out.push({ node, start, end: Date.now(), status: "running" }));
    return out;
  }, [nodes]);
  if (!runs.length) return <p className="text-sm text-muted">No node timings recorded for this run.</p>;
  const t0 = Math.min(...runs.map((r) => r.start));
  const span = Math.max(1, Math.max(...runs.map((r) => r.end)) - t0);
  const lanes = [...new Set(runs.map((r) => r.node))];
  return (
    <div className="space-y-2" role="list" aria-label="Node timeline">
      {lanes.map((lane) => (
        <div key={lane} role="listitem" className="grid grid-cols-[120px_minmax(0,1fr)] items-center gap-3">
          <span className="truncate text-xs text-muted">{NODE_LABEL[lane] ?? lane}</span>
          <div className="relative h-6 rounded-md bg-surface-2/40">
            {runs.filter((r) => r.node === lane).map((r, i) => (
              <motion.span key={i} initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ duration: 0.5, delay: i * 0.03 }} style={{
                left: `${((r.start - t0) / span) * 100}%`, width: `max(3px, ${((r.end - r.start) / span) * 100}%)`, background: r.status === "failed" ? "#FB7185" : NODE_COLOR[lane] ?? "#94A3B8", transformOrigin: "left",
              }} className={cx("absolute top-1 h-4 rounded", r.status === "running" && "animate-pulse")} title={`${NODE_LABEL[lane] ?? lane}: ${((r.end - r.start) / 1000).toFixed(2)} s (${r.status})`} />
            ))}
          </div>
        </div>
      ))}
      <div className="grid grid-cols-[120px_minmax(0,1fr)] gap-3 text-2xs text-faint"><span /><div className="flex justify-between"><span>0 s</span><span>{(span / 1000).toFixed(1)} s</span></div></div>
    </div>
  );
}

function Detail({ id }: { id: string }) {
  const qc = useQueryClient();
  const toast = useToast();
  const navigate = useNavigate();
  const q = useAnalysis(id);
  const a = q.data;
  const live = useAgentEvents(a, () => qc.invalidateQueries({ queryKey: ["analysis", id] }), true);
  const { reduced } = useEffects();
  const [logs, setLogs] = useState(false);
  const running = !!a && ACTIVE.has(a.status);
  const stages = useMemo(() => derivePipeline(a, live.nodes, live.steps, running ? live.node : null), [a, live.nodes, live.steps, live.node, running]);
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  if (!a) return <div className="shimmer h-96 rounded-2xl bg-surface/40" />;

  async function retry() {
    if (!a) return;
    try {
      if (a.conversation_id) { await api.send(a.conversation_id, a.standalone_question || a.question); navigate(`/app/studio/${a.conversation_id}`); }
      else { const r = await api.ask(a.question, a.dataset); navigate(`/app/agents/${r.id}`); }
      qc.invalidateQueries({ queryKey: ["history"] });
    } catch (e) { toast({ tone: "danger", title: "Couldn't retry", body: errorMessage(e) }); }
  }
  return (
    <div className="space-y-4">
      <GlassCard padded={false}>
        <div className="flex flex-wrap items-start gap-4 p-5">
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">{running ? <span className="inline-flex items-center gap-1.5 text-xs text-cyan"><StatusDot tone="live" />running</span> : <StatusBadge status={a.status} />}
              <span className="text-xs text-faint">{new Date(a.created_at).toLocaleString()}</span></div>
            <h2 className="mt-2 font-display text-xl font-semibold tracking-tight">{a.question}</h2>
            {a.standalone_question && a.standalone_question !== a.question && <p className="mt-1 text-sm text-muted">understood as “{a.standalone_question}”</p>}
            {a.error && <p className="mt-2 text-sm text-warn">{a.error}</p>}
          </div>
          <div className="flex flex-wrap gap-2">
            {a.conversation_id && <Link to={`/app/studio/${a.conversation_id}`} className="inline-flex h-8 items-center gap-1.5 rounded-lg border hairline px-3 text-xs text-muted hover:text-ink">Open in Studio</Link>}
            {a.trace_url && <a href={a.trace_url} target="_blank" rel="noreferrer" className="inline-flex h-8 items-center gap-1.5 rounded-lg border hairline px-3 text-xs text-muted hover:text-ink">Trace<ExternalLink className="h-3 w-3" /></a>}
            <Btn size="sm" icon={<RefreshCw className="h-3.5 w-3.5" />} onClick={() => void retry()} disabled={running}>Retry</Btn>
          </div>
        </div>
        <div className="grid grid-cols-2 gap-px border-t hairline bg-line/40 text-sm sm:grid-cols-4">
          {[["Total time", a.total_ms !== null ? `${(a.total_ms / 1000).toFixed(2)} s` : running ? "running…" : "—"], ["Steps", a.steps.length || live.steps.length],
            ["Queries", a.attempts.length], ["Tokens", (a.prompt_tokens + a.completion_tokens).toLocaleString()]].map(([k, v]) => (
            <div key={k as string} className="bg-surface/60 px-5 py-3"><div className="text-2xs text-faint">{k}</div><div className="font-display text-lg font-semibold tabular-nums">{v}</div></div>
          ))}
        </div>
      </GlassCard>

      <GlassCard title="Workflow" eyebrow="Real events from the server" icon={<Activity className="h-4 w-4" />}>
        <Pipeline stages={stages} reduced={reduced} />
      </GlassCard>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <GlassCard title="Node timeline" eyebrow="Start → finish per graph node">
          {live.connection === "connecting" && !live.nodes.length ? <div className="shimmer h-32 rounded-lg bg-surface-2/40" /> : <Timeline nodes={live.nodes} />}
        </GlassCard>
        <div>
          <AgentTrace steps={running || live.steps.length ? live.steps : a.steps} live={live} running={running} />
          <p className="mt-2 px-1 text-2xs text-faint">Quoted text is the model's stated reasoning for each step (the `thought` it returns), not hidden internal chain-of-thought.</p>
        </div>
      </div>

      <GlassCard title="Execution log" icon={<ScrollText className="h-4 w-4" />} padded={false}
        actions={<button type="button" className="text-xs text-accent hover:underline" aria-expanded={logs} onClick={() => setLogs(!logs)}>{logs ? "Hide" : `Show ${live.events.length} events`}</button>}>
        {logs && (
          <ol className="max-h-80 overflow-auto p-3 font-mono text-[11.5px] leading-6">
            {live.events.filter((e) => e.type !== "thought" || e.status === "done").map((e) => (
              <li key={e.seq} className="flex gap-3 border-b border-line/30 last:border-0">
                <span className="shrink-0 text-faint">{e.at ? new Date(e.at).toLocaleTimeString([], { hour12: false }) : ""}</span>
                <span className={cx("w-14 shrink-0", e.type === "status" ? "text-warn" : e.type === "step" ? "text-ok" : e.type === "thought" ? "text-violet" : "text-cyan")}>{e.type}</span>
                <span className="min-w-0 truncate text-ink/80">
                  {e.type === "node" ? `${e.node} ${e.status}${e.duration_ms ? ` (${e.duration_ms} ms)` : ""}${e.summary ? ` · ${e.summary}` : ""}${e.error ? ` · ${e.error}` : ""}`
                    : e.type === "step" && typeof e.step === "object" && e.step ? `step ${e.step.n} ${e.step.action} → ${e.step.status}`
                    : e.type === "thought" ? `${e.phase}${e.step ? ` step ${e.step}` : ""}: ${e.text ?? ""}` : `${e.status}${e.error ? ` · ${e.error}` : ""}`}
                </span>
              </li>
            ))}
          </ol>
        )}
      </GlassCard>
    </div>
  );
}

export default function AgentMonitor() {
  const { id } = useParams();
  const recent = useRecent(60);
  const items = recent.data?.items ?? [];
  const running = items.filter((a) => ACTIVE.has(a.status));
  const current = id ?? items[0]?.id;
  return (
    <div className="mx-auto max-w-[1600px]">
      <PageHead eyebrow="AI Agent Monitor" title="Inside every run" description="The agent's workflow, timings, steps and raw events for each question, replayed from what the server recorded." />
      <div className="grid gap-4 lg:grid-cols-[300px_minmax(0,1fr)]">
        <GlassCard title="Runs" eyebrow={running.length ? `${running.length} running` : "Most recent"} padded={false}>
          <ul className="max-h-[70vh] overflow-y-auto p-1.5">
            {recent.isLoading ? [0, 1, 2, 3, 4].map((i) => <li key={i} className="shimmer m-1 h-12 rounded-lg bg-surface-2/40" />)
              : items.length ? items.map((a) => (
                <li key={a.id}>
                  <Link to={`/app/agents/${a.id}`} aria-current={a.id === current ? "page" : undefined}
                    className={cx("flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors", a.id === current ? "bg-accent/12 text-ink ring-1 ring-inset ring-accent/30" : "text-muted hover:bg-surface-2/50 hover:text-ink")}>
                    <StatusDot tone={ACTIVE.has(a.status) ? "live" : a.status === "completed" ? "ok" : a.status === "failed" ? "danger" : "warn"} />
                    <span className="min-w-0 flex-1 truncate">{a.question}</span>
                    <span className="shrink-0 text-2xs tabular-nums text-faint">{a.total_ms !== null ? `${(a.total_ms / 1000).toFixed(0)}s` : ""}</span>
                  </Link>
                </li>
              )) : <li><Empty title="No runs yet">Ask a question in Query Studio.</Empty></li>}
          </ul>
        </GlassCard>
        {current ? <Detail key={current} id={current} /> : <GlassCard><Empty icon={<Activity className="h-5 w-5" />} title="Nothing to monitor yet">Runs appear here as soon as a question is asked.</Empty></GlassCard>}
      </div>
    </div>
  );
}
