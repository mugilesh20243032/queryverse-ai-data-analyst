import { useMemo, useState, type FormEvent } from "react";
import { motion } from "framer-motion";
import { Activity, ArrowRight, CheckCircle2, Clock3, Cpu, Database, MessageSquare, Network, Sparkles, ThumbsUp } from "lucide-react";
import { Area, AreaChart, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Link, useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { cx, errorMessage, StatusBadge, useToast } from "../shared";
import { useAuth } from "../app/auth";
import { Schema2D } from "../components/Schema2D";
import { useCurrentDataset, useDataset, useHealth, useRecent, useSchema } from "../hooks/queries";
import { useEffects } from "../lib/effects";
import { buildModel } from "../lib/schema";
import { api } from "../services/api";
import { LazySchemaGraph } from "../three/Lazy";
import { Btn, GlassCard, Stat, StatusDot } from "../ui/kit";

const tip = { contentStyle: { background: "#0b1220", border: "1px solid rgb(148 163 184 / .15)", borderRadius: 10, fontSize: 12 }, labelStyle: { color: "#F1F5F9" } };
const OUTCOME_COLORS: Record<string, string> = { completed: "#34D399", failed: "#FB7185", rejected_unsafe: "#FBBF24", needs_clarification: "#9875FF" };
const SUGGESTIONS = ["Which 10 products generated the most revenue?", "Monthly revenue trend in 2011", "Orders by weekday and hour of day"];

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

function QuickLaunch({ dataset, examples }: { dataset: string; examples: string[] }) {
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  async function go(e?: FormEvent, text = q) {
    e?.preventDefault();
    const v = text.trim();
    if (v.length < 3) return;
    setBusy(true);
    try {
      const c = await api.createConversation(undefined, dataset);
      await api.send(c.id, v);
      qc.invalidateQueries({ queryKey: ["conversations"] });
      navigate(`/app/studio/${c.id}`);
    } catch (err) {
      toast({ tone: "danger", title: "Couldn't start the query", body: errorMessage(err) });
      setBusy(false);
    }
  }
  return (
    <form onSubmit={go} className="mt-5">
      <label htmlFor="quick" className="sr-only">Ask a question</label>
      <div className="group relative flex items-center rounded-xl border hairline bg-bg/60 p-1.5 transition-[border-color,box-shadow] duration-200 focus-within:border-accent/50 focus-within:shadow-glow">
        <Sparkles className="ml-2.5 h-4 w-4 shrink-0 text-cyan" />
        <input id="quick" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask anything about the retail data…" maxLength={1000}
          className="h-10 min-w-0 flex-1 bg-transparent px-3 text-sm text-ink outline-none placeholder:text-faint" />
        <Btn type="submit" variant="primary" size="sm" loading={busy} disabled={q.trim().length < 3} icon={<ArrowRight className="h-4 w-4" />}>Run</Btn>
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        {(examples.length ? examples.slice(0, 3) : SUGGESTIONS).map((s) => (
          <button key={s} type="button" disabled={busy} onClick={() => void go(undefined, s)}
            className="ring-focus rounded-full border hairline bg-surface/50 px-3 py-1 text-xs text-muted transition-colors hover:border-accent/40 hover:text-ink">{s}</button>
        ))}
      </div>
    </form>
  );
}

export default function Overview() {
  const { me } = useAuth();
  const health = useHealth();
  const dataset = useCurrentDataset();
  const ds = useDataset();
  const schema = useSchema();
  const recent = useRecent(200);
  const { threeD, reduced, why3dOff } = useEffects();
  const [picked, setPicked] = useState<string | null>(null);
  const model = useMemo(() => (schema.data ? buildModel(schema.data) : null), [schema.data]);

  const m = useMemo(() => {
    const items = recent.data?.items ?? [];
    const done = items.filter((a) => !["queued", "running"].includes(a.status));
    const ok = done.filter((a) => a.status === "completed");
    const lat = done.map((a) => a.total_ms).filter((x): x is number => x !== null).sort((a, b) => a - b);
    const p = (q: number) => (lat.length ? lat[Math.min(lat.length - 1, Math.floor(q * lat.length))] : null);
    const days: Record<string, number> = {};
    for (let i = 13; i >= 0; i--) { const d = new Date(); d.setDate(d.getDate() - i); days[d.toISOString().slice(0, 10)] = 0; }
    for (const a of items) { const k = a.created_at.slice(0, 10); if (k in days) days[k]++; }
    const outcomes = Object.entries(done.reduce<Record<string, number>>((acc, a) => ({ ...acc, [a.status]: (acc[a.status] ?? 0) + 1 }), {}));
    return {
      n: items.length, total: recent.data?.total ?? 0, running: items.filter((a) => ["queued", "running"].includes(a.status)),
      success: done.length ? Math.round((ok.length / done.length) * 100) : null, p50: p(0.5), p95: p(0.95),
      liked: items.filter((a) => a.feedback_rating === 1).length, rated: items.filter((a) => a.feedback_rating !== null).length,
      perDay: Object.entries(days).map(([d, n]) => ({ d: d.slice(5), n })), outcomes, recent: items.slice(0, 7),
    };
  }, [recent.data]);
  const sec = (ms: number | null) => (ms === null ? "—" : `${(ms / 1000).toFixed(1)} s`);
  const sample = m.n ? `last ${m.n} of ${m.total} analyses` : "no analyses yet";
  const pickedTable = schema.data?.find((t) => t.name === picked);

  return (
    <div className="mx-auto max-w-[1500px] space-y-6">
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
        <GlassCard className="relative overflow-hidden" padded={false}>
          <div aria-hidden className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-accent/15 blur-3xl" />
          <div className="relative p-6 sm:p-8">
            <div className="text-2xs font-semibold uppercase tracking-[0.18em] text-cyan">Command center</div>
            <h1 className="mt-2 font-display text-[28px] font-semibold tracking-tight sm:text-[34px]">{greeting()}, {me?.username}.</h1>
            <p className="mt-1.5 max-w-lg text-sm text-muted">Ask the <span className="text-ink">{ds.data?.title ?? "…"}</span> dataset anything. The agent writes validated, read-only SQL and checks its own results.</p>
            <QuickLaunch dataset={dataset} examples={ds.data?.examples ?? []} />
            <div className="mt-6 grid gap-3 sm:grid-cols-3">
              {[
                { icon: Database, label: "Database", value: health.data ? (health.data.database === "ok" ? "Connected" : "Down") : health.isError ? "Unreachable" : "…", tone: health.data?.database === "ok" ? "ok" : "danger" },
                { icon: Cpu, label: "Model", value: health.data?.models.sql.replace("ollama_chat/", "") ?? "…", tone: "live" },
                { icon: Network, label: "Dataset", value: health.data ? (health.data.dataset_loaded ? `${schema.data?.length ?? "…"} tables & views` : "Not loaded") : "…", tone: health.data?.dataset_loaded ? "ok" : "warn" },
              ].map((s) => (
                <div key={s.label} className="flex items-center gap-3 rounded-xl border hairline bg-bg/40 px-3 py-2.5">
                  <s.icon className="h-4 w-4 text-faint" />
                  <div className="min-w-0"><div className="text-2xs text-faint">{s.label}</div><div className="flex items-center gap-1.5 truncate text-sm font-medium"><StatusDot tone={s.tone as "ok"} />{s.value}</div></div>
                </div>
              ))}
            </div>
          </div>
        </GlassCard>

        <GlassCard title="Data universe" eyebrow="Live schema" icon={<Network className="h-4 w-4" />} padded={false}
          actions={<Link to="/app/schema" className="text-xs text-accent hover:underline">Open explorer</Link>}>
          <div className="relative h-[340px] overflow-hidden rounded-b-xl">
            {model ? (threeD
              ? <LazySchemaGraph model={model} mode="compact" selected={picked} onSelect={setPicked} reduced={reduced}
                  fallback={<Schema2D model={model} compact selected={picked} onSelect={setPicked} />} />
              : <Schema2D model={model} compact selected={picked} onSelect={setPicked} />) : <div className="shimmer h-full bg-surface/40" />}
            {!threeD && why3dOff && <span className="absolute bottom-2 left-3 text-2xs text-faint">{why3dOff}</span>}
            {pickedTable && (
              <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="glass-strong absolute bottom-3 right-3 w-56 rounded-xl p-3 text-xs">
                <div className="font-display text-sm font-semibold">{pickedTable.name}</div>
                <div className="text-faint">{pickedTable.kind} · {pickedTable.approx_rows.toLocaleString()} rows · {pickedTable.columns.length} columns</div>
                {pickedTable.description && <p className="mt-1.5 line-clamp-3 text-muted">{pickedTable.description}</p>}
              </motion.div>
            )}
            {threeD && <span className="pointer-events-none absolute left-3 top-3 text-2xs text-faint">drag to rotate · scroll to zoom · click a node</span>}
          </div>
        </GlassCard>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Questions answered" icon={<MessageSquare className="h-4 w-4" />} value={recent.isLoading ? "…" : m.total.toLocaleString()} hint="all time" />
        <Stat label="Success rate" icon={<CheckCircle2 className="h-4 w-4" />} tone="ok" value={m.success === null ? "—" : `${m.success}%`} hint={`completed · ${sample}`} />
        <Stat label="Latency p50 / p95" icon={<Clock3 className="h-4 w-4" />} value={<>{sec(m.p50)}<span className="text-base text-faint"> / {sec(m.p95)}</span></>} hint={`question to answer · ${sample}`} />
        <Stat label="Rated helpful" icon={<ThumbsUp className="h-4 w-4" />} tone="info" value={m.rated ? `${m.liked}/${m.rated}` : "—"} hint="👍 of rated answers" />
      </div>

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_minmax(0,1fr)]">
        <GlassCard title="Query activity" eyebrow="Last 14 days" icon={<Activity className="h-4 w-4" />}>
          <div className="h-52">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={m.perDay} margin={{ top: 6, right: 6, left: -18, bottom: 0 }}>
                <defs><linearGradient id="qa" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#398BFF" stopOpacity={0.45} /><stop offset="1" stopColor="#398BFF" stopOpacity={0} /></linearGradient></defs>
                <XAxis dataKey="d" tick={{ fill: "#64748B", fontSize: 11 }} tickLine={false} axisLine={false} interval={2} />
                <YAxis allowDecimals={false} tick={{ fill: "#64748B", fontSize: 11 }} tickLine={false} axisLine={false} />
                <Tooltip {...tip} formatter={(v: number) => [v, "questions"]} />
                <Area type="monotone" dataKey="n" stroke="#398BFF" strokeWidth={2} fill="url(#qa)" animationDuration={reduced ? 0 : 700} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </GlassCard>
        <GlassCard title="Outcomes" eyebrow={sample}>
          <div className="flex h-52 items-center gap-4">
            <div className="h-full w-1/2 min-w-[120px]">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={m.outcomes.map(([k, v]) => ({ k, v }))} dataKey="v" nameKey="k" innerRadius="58%" outerRadius="88%" paddingAngle={2} stroke="none" animationDuration={reduced ? 0 : 700}>
                    {m.outcomes.map(([k]) => <Cell key={k} fill={OUTCOME_COLORS[k] ?? "#94A3B8"} />)}
                  </Pie>
                  <Tooltip {...tip} />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <ul className="space-y-2 text-xs">
              {m.outcomes.length ? m.outcomes.map(([k, v]) => (
                <li key={k} className="flex items-center gap-2"><span className="h-2 w-2 rounded-full" style={{ background: OUTCOME_COLORS[k] ?? "#94A3B8" }} />
                  <span className="text-muted">{k.replaceAll("_", " ")}</span><span className="ml-auto tabular-nums text-ink">{v}</span></li>
              )) : <li className="text-muted">No finished analyses yet.</li>}
            </ul>
          </div>
        </GlassCard>
        <GlassCard title="Agent status" eyebrow="Right now" icon={<Cpu className="h-4 w-4" />}
          actions={<Link to="/app/agents" className="text-xs text-accent hover:underline">Monitor</Link>}>
          {m.running.length ? (
            <ul className="space-y-2">
              {m.running.map((a) => (
                <li key={a.id}><Link to={`/app/agents/${a.id}`} className="flex items-center gap-2 rounded-lg border border-cyan/20 bg-cyan/5 px-3 py-2 text-sm hover:border-cyan/40">
                  <StatusDot tone="live" /><span className="truncate">{a.question}</span></Link></li>
              ))}
            </ul>
          ) : (
            <div className="flex h-44 flex-col items-center justify-center text-center">
              <span className="grid h-11 w-11 place-items-center rounded-2xl border hairline bg-surface-2/50"><StatusDot tone="idle" /></span>
              <p className="mt-3 text-sm text-muted">Idle: no question is being worked on.</p>
            </div>
          )}
        </GlassCard>
      </div>

      <GlassCard title="Recent queries" icon={<Clock3 className="h-4 w-4" />} padded={false} actions={<Link to="/app/history" className="text-xs text-accent hover:underline">All history</Link>}>
        {m.recent.length ? (
          <ul className="divide-y divide-line/60">
            {m.recent.map((a, i) => (
              <motion.li key={a.id} initial={reduced ? false : { opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * 0.04 }}>
                <Link to={a.conversation_id ? `/app/studio/${a.conversation_id}` : `/app/agents/${a.id}`}
                  className="flex items-center gap-4 px-4 py-3 text-sm transition-colors hover:bg-surface-2/40">
                  <span className="min-w-0 flex-1 truncate">{a.question}</span>
                  <span className="hidden text-xs tabular-nums text-faint sm:block">{a.row_count} rows</span>
                  <span className="hidden w-14 text-right text-xs tabular-nums text-faint sm:block">{sec(a.total_ms)}</span>
                  <StatusBadge status={a.status} />
                </Link>
              </motion.li>
            ))}
          </ul>
        ) : <p className={cx("p-6 text-sm text-muted", recent.isLoading && "shimmer")}>{recent.isLoading ? "Loading…" : "No questions yet: try the launcher above."}</p>}
      </GlassCard>
    </div>
  );
}
