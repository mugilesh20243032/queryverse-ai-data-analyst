import { useState, type ReactNode } from "react";
import { motion } from "framer-motion";
import { Activity, BookOpen, Cpu, Database, Lock, Pencil, PlugZap, ShieldCheck, Table2, Unplug } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { cx, ErrorState } from "../shared";
import { AddDataset } from "../components/AddDataset";
import { useCurrentDataset, useDataset, useDatasets, useHealth } from "../hooks/queries";
import { useUi } from "../lib/store";
import { api } from "../services/api";
import { Btn, GlassCard, PageHead, StatusDot, Tip } from "../ui/kit";

function Row({ k, v }: { k: string; v: ReactNode }) {
  return <div className="flex items-baseline justify-between gap-4 border-b border-line/40 py-2 text-sm last:border-0"><dt className="text-muted">{k}</dt><dd className="text-right">{v}</dd></div>;
}

export default function Databases() {
  const health = useHealth();
  const ds = useDataset();
  const list = useDatasets();
  const current = useCurrentDataset();
  const setDataset = useUi((st) => st.setDataset);
  const qc = useQueryClient();
  const [test, setTest] = useState<{ ok: boolean; ms: number; at: Date; msg: string } | null>(null);
  const [testing, setTesting] = useState(false);
  const h = health.data;

  async function runTest() {
    setTesting(true);
    const t0 = performance.now();
    try {
      const r = await api.health();
      qc.setQueryData(["health"], r);
      setTest({ ok: r.ok, ms: Math.round(performance.now() - t0), at: new Date(), msg: r.ok ? "Database reachable and dataset loaded" : r.database !== "ok" ? "Database unreachable" : "Connected, but the dataset isn't loaded" });
    } catch (e) {
      setTest({ ok: false, ms: Math.round(performance.now() - t0), at: new Date(), msg: (e as Error).message });
    } finally { setTesting(false); }
  }
  const serverOnly = "Connections are configured on the server (environment variables), not from the browser.";

  return (
    <div className="mx-auto max-w-[1400px]">
      <PageHead eyebrow="Database Manager" title="Connections" description="The database this workspace queries, its live status, schema and the limits every query runs under. Credentials and host never reach the browser." />
      <div className="mb-6"><AddDataset /></div>
      <section aria-label="Datasets" className="mb-6">
        <h2 className="mb-3 font-display text-base font-semibold">Datasets <span className="text-sm font-normal text-faint">· {list.data?.length ?? "…"} loaded, each a read-only schema</span></h2>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
          {(list.data ?? []).map((d, i) => {
            const on = d.id === current;
            return (
              <motion.article key={d.id} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.05 }}
                className={cx("glass flex flex-col rounded-xl p-4", on && "ring-1 ring-inset ring-accent/40")}>
                <div className="flex items-start gap-2">
                  <div className="min-w-0 flex-1"><h3 className="font-display font-semibold">{d.title}</h3><div className="font-mono text-2xs text-faint">schema {d.id}</div></div>
                  {on && <span className="rounded-full bg-accent/15 px-2 py-0.5 text-2xs text-accent">in use</span>}
                </div>
                <p className="mt-2 line-clamp-3 text-xs text-muted">{d.description}</p>
                <dl className="mt-3 grid grid-cols-3 gap-2 text-center">
                  {[["tables", d.tables + (d.views ? `+${d.views}v` : "")], ["rows", d.rows >= 1e6 ? `${(d.rows / 1e6).toFixed(1)}M` : d.rows >= 1e3 ? `${Math.round(d.rows / 1e3)}k` : d.rows], ["FKs", d.relationships]].map(([k, v]) => (
                    <div key={k as string} className="rounded-lg bg-bg/50 py-1.5"><dt className="text-2xs text-faint">{k}</dt><dd className="font-display text-sm font-semibold tabular-nums">{v}</dd></div>
                  ))}
                </dl>
                <div className="mt-3 text-2xs text-faint">{d.period} · {d.currency} · {d.license}</div>
                <div className="mt-3 flex items-center gap-2 pt-1">
                  <Btn size="sm" variant={on ? "outline" : "primary"} disabled={on} onClick={() => setDataset(d.id)}>{on ? "Selected" : "Use this dataset"}</Btn>
                  {d.source && <a href={d.source} target="_blank" rel="noreferrer" className="text-2xs text-accent hover:underline">Source ↗</a>}
                </div>
              </motion.article>
            );
          })}
        </div>
      </section>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
        <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="glass relative overflow-hidden rounded-2xl">
          <div aria-hidden className="pointer-events-none absolute -right-16 -top-20 h-60 w-60 rounded-full bg-accent/15 blur-3xl" />
          <div className="relative p-6">
            <div className="flex flex-wrap items-start gap-4">
              <span className="grid h-12 w-12 place-items-center rounded-2xl bg-gradient-to-br from-accent/30 to-violet/25 text-ink ring-1 ring-inset ring-white/10"><Database className="h-6 w-6" /></span>
              <div className="min-w-0 flex-1">
                <h2 className="font-display text-xl font-semibold">{ds.data?.title ?? "…"}</h2>
                <p className="text-sm text-muted">PostgreSQL · schema <span className="font-mono text-ink/90">{current}</span></p>
              </div>
              <span className={cx("inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs", h?.ok ? "border-ok/30 bg-ok/10 text-ok" : health.isLoading ? "hairline text-muted" : "border-danger/30 bg-danger/10 text-danger")}>
                <StatusDot tone={h?.ok ? "ok" : health.isLoading ? "idle" : "danger"} />{health.isLoading ? "Checking" : h?.ok ? "Connected" : "Unavailable"}
              </span>
            </div>
            <dl className="mt-6 grid gap-x-8 md:grid-cols-2">
              <div>
                <Row k="Connection type" v="PostgreSQL" />
                <Row k="Host" v={<span className="inline-flex items-center gap-1.5 text-muted"><Lock className="h-3.5 w-3.5" />hidden · server-side</span>} />
                <Row k="Credentials" v={<span className="text-muted">never sent to the browser</span>} />
              </div>
              <div>
                <Row k="Query role" v={<span className="inline-flex items-center gap-1.5"><ShieldCheck className="h-3.5 w-3.5 text-ok" />SELECT-only, read-only</span>} />
                <Row k="Dataset loaded" v={h ? (h.dataset_loaded ? "yes" : "no") : "…"} />
                <Row k="Tracing" v={h ? (h.tracing ? "Langfuse on" : "off") : "…"} />
              </div>
            </dl>
            <div className="mt-6 flex flex-wrap items-center gap-2">
              <Btn variant="primary" icon={<PlugZap className="h-4 w-4" />} loading={testing} onClick={() => void runTest()}>Test connection</Btn>
              <span className="group/tip relative"><Btn icon={<Pencil className="h-4 w-4" />} disabled aria-describedby="server-only">Edit</Btn><Tip side="top">{serverOnly}</Tip></span>
              <span className="group/tip relative"><Btn variant="danger" icon={<Unplug className="h-4 w-4" />} disabled aria-describedby="server-only">Disconnect</Btn><Tip side="top">{serverOnly}</Tip></span>
              <span id="server-only" className="sr-only">{serverOnly}</span>
            </div>
            {test && (
              <motion.p initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} role="status"
                className={cx("mt-4 rounded-lg border px-3 py-2 text-sm", test.ok ? "border-ok/30 bg-ok/10 text-ok" : "border-danger/30 bg-danger/10 text-danger")}>
                {test.ok ? "✓" : "✕"} {test.msg} · {test.ms} ms round trip · {test.at.toLocaleTimeString()}
              </motion.p>
            )}
            <p className="mt-4 text-2xs text-faint">{serverOnly} One connection is configured for this workspace.</p>
          </div>
        </motion.div>

        <div className="space-y-4">
          <GlassCard title="Language model" icon={<Cpu className="h-4 w-4" />}>
            <dl><Row k="Reasoning" v={<span className="font-mono text-xs">{h?.models.reasoning ?? "…"}</span>} /><Row k="SQL" v={<span className="font-mono text-xs">{h?.models.sql ?? "…"}</span>} /></dl>
          </GlassCard>
          <GlassCard title="Query limits" icon={<Activity className="h-4 w-4" />}>
            {ds.data ? (
              <dl>
                <Row k="Row cap per query" v={ds.data.limits.max_rows.toLocaleString()} />
                <Row k="Statement timeout" v={`${ds.data.limits.query_timeout_ms / 1000} s`} />
                <Row k="Agent steps / query attempts" v={`${ds.data.limits.max_agent_steps} / ${ds.data.limits.max_query_attempts}`} />
                <Row k="Time budget per question" v={`${ds.data.limits.time_budget_s} s`} />
              </dl>
            ) : ds.isError ? <ErrorState compact error={ds.error} /> : <div className="shimmer h-28 rounded-lg bg-surface-2/40" />}
          </GlassCard>
        </div>
      </div>

      {ds.data && (
        <div className="mt-4 grid gap-4 xl:grid-cols-2">
          <GlassCard title="Schema" eyebrow={`${ds.data.period} · ${ds.data.currency}`} icon={<Table2 className="h-4 w-4" />} padded={false}>
            <ul className="divide-y divide-line/40">
              {Object.entries(ds.data.tables).map(([t, n]) => (
                <li key={t} className="flex items-center gap-3 px-4 py-2.5 text-sm"><span className="font-mono">{t}</span>
                  <span className="ml-auto tabular-nums text-muted">{n > 0 ? `${n.toLocaleString()} rows (approx.)` : "estimate not collected yet"}</span></li>
              ))}
            </ul>
          </GlassCard>
          <GlassCard title="Data quality notes" eyebrow={`${ds.data.license} · source`} icon={<BookOpen className="h-4 w-4" />}>
            <ul className="list-disc space-y-1.5 pl-5 text-sm text-muted">{ds.data.quality_notes.map((n) => <li key={n}>{n}</li>)}</ul>
            <p className="mt-3 text-2xs text-faint">{ds.data.citation}</p>
          </GlassCard>
        </div>
      )}
    </div>
  );
}
