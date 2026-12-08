import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { ChevronDown, ChevronLeft, ChevronRight, Copy, ExternalLink, History as HistoryIcon, RefreshCw, Search, Star } from "lucide-react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { CodeBlock, cx, errorMessage, ErrorState, StatusBadge, useDebounced, useToast } from "../shared";
import { useDatasets, useHistory } from "../hooks/queries";
import { useUi } from "../lib/store";
import { api } from "../services/api";
import type { AnalysisSummary } from "../types/api";
import { Btn, Empty, GlassCard, IconBtn, PageHead } from "../ui/kit";

const PAGE = 20;
const STATUSES = [["", "All outcomes"], ["completed", "Completed"], ["failed", "No answer"], ["rejected_unsafe", "Blocked"], ["needs_clarification", "Clarify"]] as const;

function Preview({ id }: { id: string }) {
  const q = useQuery({ queryKey: ["analysis", id], queryFn: () => api.analysis(id) });
  if (q.isLoading) return <div className="shimmer h-24 rounded-lg bg-surface-2/40" />;
  if (q.isError || !q.data) return <ErrorState compact error={q.error} onRetry={() => q.refetch()} />;
  const a = q.data;
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
      {a.sql ? <CodeBlock code={a.sql} language="sql" title="Executed SQL" /> : <p className="text-sm text-muted">No SQL was executed{a.error ? `: ${a.error}` : "."}</p>}
      <div className="space-y-2 text-sm">
        {a.summary && <p className="text-ink/90">{a.summary}</p>}
        <p className="text-xs text-faint">{a.steps.length} agent step{a.steps.length === 1 ? "" : "s"} · {a.attempts.length} quer{a.attempts.length === 1 ? "y" : "ies"} · {a.prompt_tokens + a.completion_tokens} tokens{a.model ? ` · ${a.model}` : ""}</p>
        {a.investigation && <p className="text-xs text-faint">Database check: {a.investigation.verdict.replaceAll("_", " ")}</p>}
      </div>
    </div>
  );
}

export default function History() {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [since, setSince] = useState("");
  const [until, setUntil] = useState("");
  const [favOnly, setFavOnly] = useState(false);
  const [dataset, setDatasetFilter] = useState("");
  const datasets = useDatasets();
  const [offset, setOffset] = useState(0);
  const [open, setOpen] = useState<string | null>(null);
  const favorites = useUi((s) => s.favorites);
  const toggleFav = useUi((s) => s.toggleFavorite);
  const setPrefill = useUi((s) => s.setPrefill);
  const navigate = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const history = useHistory({ q: useDebounced(q), status, limit: PAGE, offset, dataset: dataset || undefined,
    since: since ? new Date(since).toISOString() : undefined, until: until ? new Date(`${until}T23:59:59`).toISOString() : undefined });
  const d = history.data;
  const rows = (d?.items ?? []).filter((h) => !favOnly || favorites[h.id]);

  async function rerun(h: AnalysisSummary) {
    try {
      if (h.conversation_id) {
        await api.send(h.conversation_id, h.question);
        qc.invalidateQueries({ queryKey: ["conversation", h.conversation_id] });
        navigate(`/app/studio/${h.conversation_id}`);
      } else {
        const r = await api.ask(h.question, h.dataset);
        navigate(`/app/agents/${r.id}`);
      }
    } catch (e) { toast({ tone: "danger", title: "Couldn't re-run", body: errorMessage(e) }); }
  }
  const reset = () => setOffset(0);
  const input = "ring-focus h-9 rounded-lg border hairline bg-bg/60 px-3 text-sm text-ink placeholder:text-faint";

  return (
    <div className="mx-auto max-w-[1400px]">
      <PageHead eyebrow="Query History" title="Every question, kept" description="Search, filter and reopen past questions. Re-run asks the agent again for real; favourites are saved on this device." />
      <GlassCard padded={false}>
        <div role="search" className="flex flex-wrap items-center gap-2 border-b hairline p-3">
          <label className="relative min-w-[220px] flex-1">
            <span className="sr-only">Search questions</span>
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-faint" />
            <input value={q} onChange={(e) => { setQ(e.target.value); reset(); }} placeholder="Search questions" aria-label="Search questions" className={cx(input, "w-full pl-9")} />
          </label>
          <select aria-label="Status" value={status} onChange={(e) => { setStatus(e.target.value); reset(); }} className={cx(input, "pr-8")}>
            {STATUSES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
          <select aria-label="Dataset" value={dataset} onChange={(e) => { setDatasetFilter(e.target.value); reset(); }} className={cx(input, "pr-8")}>
            <option value="">All datasets</option>{(datasets.data ?? []).map((d) => <option key={d.id} value={d.id}>{d.title}</option>)}
          </select>
          <label className="flex items-center gap-2 text-xs text-muted">From <input type="date" value={since} onChange={(e) => { setSince(e.target.value); reset(); }} className={input} /></label>
          <label className="flex items-center gap-2 text-xs text-muted">To <input type="date" value={until} onChange={(e) => { setUntil(e.target.value); reset(); }} className={input} /></label>
          <Btn size="sm" variant={favOnly ? "primary" : "outline"} icon={<Star className="h-3.5 w-3.5" />} aria-pressed={favOnly} onClick={() => setFavOnly(!favOnly)}>Favourites</Btn>
        </div>
        {history.isError ? <div className="p-4"><ErrorState error={history.error} onRetry={() => history.refetch()} /></div> : (
          <div role="table" aria-label="Query history" className="text-sm">
            <div role="row" className="hidden grid-cols-[minmax(0,1fr)_120px_70px_80px_150px_132px] gap-3 border-b hairline px-4 py-2 text-2xs font-semibold uppercase tracking-wide text-faint md:grid">
              <span role="columnheader">Question</span><span role="columnheader">Status</span><span role="columnheader" className="text-right">Rows</span>
              <span role="columnheader" className="text-right">Duration</span><span role="columnheader">Asked</span><span role="columnheader" className="text-right">Actions</span>
            </div>
            {history.isLoading ? [0, 1, 2, 3].map((i) => <div key={i} className="shimmer m-3 h-10 rounded-lg bg-surface-2/40" />)
              : !rows.length ? <Empty icon={<HistoryIcon className="h-5 w-5" />} title={favOnly ? "No favourites on this page" : "No questions match"}>{favOnly ? "Star a question to keep it here." : "Ask something in Query Studio first."}</Empty>
              : rows.map((h) => {
                const fav = !!favorites[h.id];
                const expanded = open === h.id;
                return (
                  <div role="row" key={h.id} className="border-b border-line/40 last:border-0">
                    <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 px-4 py-3 transition-colors hover:bg-surface-2/30 md:grid-cols-[minmax(0,1fr)_120px_70px_80px_150px_132px]">
                      <span role="cell" className="min-w-0">
                        <button type="button" onClick={() => setOpen(expanded ? null : h.id)} aria-expanded={expanded} className="ring-focus flex w-full min-w-0 items-center gap-2 rounded text-left">
                          <ChevronDown className={cx("h-4 w-4 shrink-0 text-faint transition-transform duration-200", expanded && "rotate-180")} />
                          <span className="truncate font-medium">{h.question}</span>
                          <span className="shrink-0 rounded bg-surface-2 px-1.5 py-0.5 font-mono text-2xs text-cyan">{h.dataset}</span>
                        </button>
                      </span>
                      <span role="cell" className="hidden md:block"><StatusBadge status={h.status} /></span>
                      <span role="cell" className="hidden text-right tabular-nums text-muted md:block">{h.row_count}</span>
                      <span role="cell" className="hidden text-right tabular-nums text-muted md:block">{h.total_ms !== null ? `${(h.total_ms / 1000).toFixed(1)} s` : "—"}</span>
                      <span role="cell" className="hidden text-xs text-faint md:block">{new Date(h.created_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}</span>
                      <span role="cell" className="flex justify-end">
                        <IconBtn label={fav ? "Remove from favourites" : "Add to favourites"} onClick={() => toggleFav(h.id, h.question)} active={fav}>
                          <Star className={cx("h-4 w-4", fav && "fill-warn text-warn")} />
                        </IconBtn>
                        <IconBtn label="Re-run" onClick={() => void rerun(h)}><RefreshCw className="h-4 w-4" /></IconBtn>
                        <IconBtn label="Duplicate into Query Studio" onClick={() => { setPrefill(h.question); navigate("/app/studio"); }}><Copy className="h-4 w-4" /></IconBtn>
                        <IconBtn label="Open details" onClick={() => navigate(h.conversation_id ? `/app/studio/${h.conversation_id}` : `/app/agents/${h.id}`)}><ExternalLink className="h-4 w-4" /></IconBtn>
                      </span>
                    </div>
                    <AnimatePresence initial={false}>
                      {expanded && (
                        <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.22 }} className="overflow-hidden">
                          <div className="px-4 pb-4 pl-10"><Preview id={h.id} /></div>
                        </motion.div>
                      )}
                    </AnimatePresence>
                  </div>
                );
              })}
          </div>
        )}
        {d && d.total > PAGE && (
          <div className="flex items-center justify-between border-t hairline px-4 py-3 text-xs text-muted">
            <span>{offset + 1}–{Math.min(offset + PAGE, d.total)} of {d.total}</span>
            <div className="flex gap-1">
              <IconBtn label="Previous page" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}><ChevronLeft className="h-4 w-4" /></IconBtn>
              <IconBtn label="Next page" disabled={offset + PAGE >= d.total} onClick={() => setOffset(offset + PAGE)}><ChevronRight className="h-4 w-4" /></IconBtn>
            </div>
          </div>
        )}
      </GlassCard>
    </div>
  );
}
