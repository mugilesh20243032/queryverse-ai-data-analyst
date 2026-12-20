import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle, BookOpenText, Check, ChevronDown, Copy, Download, FileCode2, MessageSquarePlus, Pencil, RefreshCw, RotateCcw, Send, ShieldCheck, Sparkles, Trash2, Wand2,
} from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { cx, errorMessage, StatusBadge, useToast } from "../shared";
import { AgentTrace, DiagnosisView } from "../components/AgentTrace";
import { SqlEditor } from "../components/editor/SqlEditor";
import { Pipeline } from "../components/Pipeline";
import { FeedbackBar } from "../components/Results";
import { Workbench } from "../components/Workbench";
import { ACTIVE, useAgentEvents, useConversation, useConversations, useCurrentDataset, useDataset, type LiveState } from "../hooks/queries";
import { useEffects } from "../lib/effects";
import { derivePipeline } from "../lib/pipeline";
import { useUi } from "../lib/store";
import { api } from "../services/api";
import type { Analysis } from "../types/api";
import { Btn, Empty, IconBtn, Segmented } from "../ui/kit";
import { FollowUpNote } from "../components/FollowUpNote";
import { NoticeBanner, SuggestionChips, VerdictBadge, verdictOf } from "../components/Verdict";
import { AnalysisProgress, AnalysisReport, InsightList } from "../components/Report";

const SUGGESTED = [
  "Which 10 products generated the most revenue?",
  "What was the monthly revenue trend in 2011?",
  "How much did customers in the UK spend in total?",
  "Monthly revenue for the top 5 countries outside the United Kingdom",
  "Orders by weekday and hour of day",
  "Who are the top 5 customers by total spend?",
];

function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "application/sql" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/* ---------------------------------------------------------------- left: conversations, thread, prompt */
function ConversationPicker({ cid }: { cid?: string }) {
  const convs = useConversations();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const current = convs.data?.items.find((c) => c.id === cid);
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState("");
  async function rename() {
    setEditing(false);
    if (!cid || !title.trim()) return;
    try { await api.renameConversation(cid, title.trim()); qc.invalidateQueries({ queryKey: ["conversations"] }); qc.invalidateQueries({ queryKey: ["conversation", cid] }); }
    catch (e) { toast({ tone: "danger", title: "Couldn't rename", body: errorMessage(e) }); }
  }
  async function remove() {
    if (!cid || !window.confirm("Delete this chat and all its answers?")) return;
    try { await api.deleteConversation(cid); qc.invalidateQueries({ queryKey: ["conversations"] }); navigate("/app/studio"); }
    catch (e) { toast({ tone: "danger", title: "Couldn't delete", body: errorMessage(e) }); }
  }
  return (
    <div className="relative border-b hairline p-3">
      <div className="flex items-center gap-1.5">
        {editing ? (
          <input autoFocus aria-label="Chat title" value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} onBlur={rename}
            onKeyDown={(e) => { if (e.key === "Enter") void rename(); if (e.key === "Escape") setEditing(false); }}
            className="ring-focus h-9 min-w-0 flex-1 rounded-lg border hairline bg-bg/70 px-2.5 text-sm" />
        ) : (
          <button type="button" aria-haspopup="listbox" aria-expanded={open} onClick={() => setOpen(!open)}
            className="ring-focus flex h-9 min-w-0 flex-1 items-center gap-2 rounded-lg px-2 text-left hover:bg-surface-2/60">
            <span className="min-w-0 flex-1 truncate font-display text-sm font-semibold">{current?.title ?? (cid ? "…" : "New chat")}</span>
            {current && <span className="shrink-0 rounded bg-surface-2 px-1.5 py-0.5 font-mono text-2xs text-cyan">{current.dataset}</span>}
            <ChevronDown className={cx("h-4 w-4 shrink-0 text-faint transition-transform", open && "rotate-180")} />
          </button>
        )}
        {cid && !editing && <IconBtn label="Rename chat" onClick={() => { setTitle(current?.title ?? ""); setEditing(true); }}><Pencil className="h-3.5 w-3.5" /></IconBtn>}
        {cid && <IconBtn label="Delete chat" onClick={() => void remove()}><Trash2 className="h-3.5 w-3.5" /></IconBtn>}
        <IconBtn label="New chat" onClick={() => navigate("/app/studio")}><MessageSquarePlus className="h-4 w-4" /></IconBtn>
      </div>
      <AnimatePresence>
        {open && (
          <motion.ul initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -4 }} transition={{ duration: 0.15 }} role="listbox" aria-label="Chats"
            className="glass-strong absolute inset-x-3 top-full z-30 mt-1 max-h-80 overflow-y-auto rounded-xl p-1.5 shadow-md">
            {(convs.data?.items ?? []).map((c) => (
              <li key={c.id} role="option" aria-selected={c.id === cid}>
                <Link to={`/app/studio/${c.id}`} onClick={() => setOpen(false)} className={cx("flex items-center gap-2 rounded-lg px-2.5 py-2 text-sm hover:bg-surface-2/70", c.id === cid && "bg-surface-2/70")}>
                  <span className="min-w-0 flex-1 truncate">{c.title}</span>
                  <span className="shrink-0 font-mono text-2xs text-faint">{c.dataset}</span>
                  {c.last_status && ACTIVE.has(c.last_status) ? <span className="text-2xs text-cyan">answering…</span> : <span className="text-2xs text-faint">{c.turns}</span>}
                </Link>
              </li>
            ))}
            {!convs.data?.items.length && <li className="px-2.5 py-3 text-sm text-muted">No chats yet.</li>}
          </motion.ul>
        )}
      </AnimatePresence>
    </div>
  );
}

function TurnItem({ a, selected, onSelect }: { a: Analysis; selected: boolean; onSelect: () => void }) {
  const running = ACTIVE.has(a.status);
  return (
    <li>
      <button type="button" onClick={onSelect} aria-current={selected ? "true" : undefined} aria-label={`Turn ${a.turn}: ${a.question}`}
        className={cx("ring-focus w-full rounded-xl border p-3 text-left transition-[border-color,background] duration-200",
          selected ? "border-accent/40 bg-accent/[0.08]" : "border-transparent hover:border-line hover:bg-surface-2/40")}>
        <div className="flex items-start gap-2">
          <span className="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full bg-gradient-to-br from-accent to-violet text-[10px] font-bold text-accent-ink">Q</span>
          <p className="min-w-0 flex-1 text-sm leading-snug text-ink">{a.question}</p>
        </div>
        <FollowUpNote a={a} className="mt-1.5 pl-7" />
        <div className="mt-2 flex items-center gap-2 pl-7">
          {running ? <span className="inline-flex items-center gap-1.5 text-2xs text-cyan"><span className="h-1.5 w-1.5 animate-pulse rounded-full bg-cyan" />working…</span>
            : verdictOf(a) ? <VerdictBadge a={a} /> : <StatusBadge status={a.status} />}
          {!running && a.total_ms !== null && <span className="text-2xs tabular-nums text-faint">{(a.total_ms / 1000).toFixed(1)} s</span>}
        </div>
        {!running && a.summary && <p className="mt-1.5 line-clamp-2 pl-7 text-xs text-muted">{a.summary}</p>}
      </button>
    </li>
  );
}

function Prompt({ cid, busy, onSent, hasTurns, dataset, examples }: {
  cid?: string; busy: boolean; onSent: (cid: string) => void; hasTurns: boolean; dataset: string; examples: string[];
}) {
  const prefill = useUi((s) => s.prefill);
  const setPrefill = useUi((s) => s.setPrefill);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [deep, setDeep] = useState(false);
  const navigate = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const ref = useRef<HTMLTextAreaElement>(null);
  useEffect(() => { if (prefill) { setText(prefill); setPrefill(null); ref.current?.focus(); } }, [prefill, setPrefill]);

  async function send(e?: FormEvent, value = text) {
    e?.preventDefault();
    const q = value.trim();
    if (q.length < 3 || sending || busy) return;
    setSending(true);
    try {
      let id = cid;
      if (!id) { id = (await api.createConversation(undefined, dataset)).id; navigate(`/app/studio/${id}`); }
      await api.send(id, q, deep ? "analysis" : undefined);
      setText("");
      await qc.invalidateQueries({ queryKey: ["conversation", id] });
      qc.invalidateQueries({ queryKey: ["conversations"] });
      onSent(id);
    } catch (err) {
      toast({ tone: "danger", title: "Couldn't send", body: errorMessage(err) });
    } finally {
      setSending(false);
    }
  }
  return (
    <form onSubmit={send} className="border-t hairline p-3">
      {!hasTurns && (
        <div className="mb-3 flex flex-wrap gap-1.5">
          {(examples.length ? examples : SUGGESTED).map((s) => (
            <button key={s} type="button" disabled={sending} onClick={() => void send(undefined, s)}
              className="ring-focus rounded-full border hairline bg-surface/50 px-2.5 py-1 text-2xs text-muted transition-colors hover:border-accent/40 hover:text-ink">{s}</button>
          ))}
        </div>
      )}
      <label htmlFor="message" className="sr-only">Message</label>
      <div className="group relative rounded-xl p-px transition-[background] duration-300 [background:linear-gradient(var(--tw-gradient-stops))] from-line/60 to-line/60 focus-within:from-accent focus-within:via-cyan focus-within:to-violet bg-gradient-to-r">
        <div className="rounded-[11px] bg-[#0b1322]">
          <textarea ref={ref} id="message" rows={3} maxLength={1000} value={text} onChange={(e) => setText(e.target.value)}
            placeholder={busy ? "Wait for the current answer…" : hasTurns ? "Ask a follow-up: “only for Germany”, “show it as a line chart”…" : "Ask your data anything…"}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void send(); } }}
            className="block w-full resize-none bg-transparent px-3.5 pt-3 text-sm leading-relaxed text-ink outline-none placeholder:text-faint" />
          <div className="flex items-center justify-between gap-2 px-2.5 pb-2.5">
            <label className="inline-flex cursor-pointer items-center gap-1.5 text-2xs text-muted" title="Answer from several angles (3-5 queries) with a report. Takes about a minute. Questions like 'analyse…' or 'deep dive…' turn this on by themselves.">
              <input type="checkbox" className="accent-[#398BFF]" checked={deep} onChange={(e) => setDeep(e.target.checked)} />
              Deep analysis
            </label>
            <span className="hidden text-2xs text-faint sm:inline">Enter to send · Shift+Enter new line</span>
            <Btn type="submit" variant="primary" size="sm" loading={sending} disabled={busy || text.trim().length < 3} icon={<Send className="h-3.5 w-3.5" />}>Send</Btn>
          </div>
        </div>
      </div>
    </form>
  );
}

/* ---------------------------------------------------------------- center: SQL editor */
function SqlPanel({ a, onRegenerate, onExplain, busy }: { a: Analysis | undefined; onRegenerate: () => void; onExplain: () => void; busy: boolean }) {
  const original = useMemo(() => {
    if (!a) return "";
    if (a.sql) return a.sql;
    const last = [...a.steps].reverse().find((s) => s.args.sql);
    return last?.args.sql ?? a.attempts[a.attempts.length - 1]?.sql ?? "";
  }, [a]);
  const [sql, setSql] = useState(original);
  const [copied, setCopied] = useState(false);
  const toast = useToast();
  useEffect(() => setSql(original), [original]);
  const edited = sql !== original;
  async function format() {
    try {
      const { format: fmt } = await import("sql-formatter");
      setSql(fmt(sql, { language: "postgresql", keywordCase: "upper", tabWidth: 2 }));
    } catch {
      toast({ tone: "danger", title: "Couldn't format this SQL" });
    }
  }
  const validated = !!a?.sql;
  return (
    <section aria-label="SQL" className="glass flex min-h-0 flex-col overflow-hidden rounded-xl">
      <header className="flex flex-wrap items-center gap-2 border-b hairline px-3 py-2">
        <FileCode2 className="h-4 w-4 text-accent" />
        <span className="font-display text-sm font-semibold">SQL</span>
        {validated ? <span className="inline-flex items-center gap-1 rounded-full bg-ok/10 px-2 py-0.5 text-2xs text-ok"><ShieldCheck className="h-3 w-3" />validated · read-only · executed</span>
          : original ? <span className="rounded-full bg-warn/10 px-2 py-0.5 text-2xs text-warn">last proposed query: not executed</span> : null}
        {edited && <span className="rounded-full bg-violet/15 px-2 py-0.5 text-2xs text-violet">edited locally</span>}
        <div className="ml-auto flex items-center">
          <IconBtn label="Format SQL" onClick={() => void format()} disabled={!sql}><Wand2 className="h-4 w-4" /></IconBtn>
          <IconBtn label={copied ? "Copied" : "Copy SQL"} disabled={!sql}
            onClick={async () => { try { await navigator.clipboard.writeText(sql); setCopied(true); setTimeout(() => setCopied(false), 1200); } catch { /* blocked */ } }}>
            {copied ? <Check className="h-4 w-4 text-ok" /> : <Copy className="h-4 w-4" />}
          </IconBtn>
          <IconBtn label="Download .sql" disabled={!sql} onClick={() => download("query.sql", sql)}><Download className="h-4 w-4" /></IconBtn>
          <IconBtn label="Reset to the executed SQL" disabled={!edited} onClick={() => setSql(original)}><RotateCcw className="h-4 w-4" /></IconBtn>
          <span className="mx-1 h-5 w-px bg-line" />
          <Btn size="sm" variant="ghost" icon={<BookOpenText className="h-3.5 w-3.5" />} onClick={onExplain} disabled={!a}>Explain SQL</Btn>
          <Btn size="sm" variant="ghost" icon={<RefreshCw className="h-3.5 w-3.5" />} onClick={onRegenerate} disabled={!a || busy}>Regenerate</Btn>
        </div>
      </header>
      <div className="relative min-h-[180px] flex-1">
        {original || sql ? <SqlEditor value={sql} onChange={setSql} ariaLabel="SQL editor" /> : (
          <div className="grid h-full place-items-center p-6 text-center text-sm text-faint">
            {a && ACTIVE.has(a.status) ? "The agent is drafting a query…" : "The SQL the agent runs appears here."}
          </div>
        )}
      </div>
      {edited && (
        <p className="border-t hairline px-3 py-1.5 text-2xs text-faint">
          Edits stay in this editor for copying or downloading. Queries are only run by the agent after validation, so edited SQL isn't executed here.
        </p>
      )}
    </section>
  );
}

/* ---------------------------------------------------------------- right: insight */
function Insight({ a, live, tab, setTab }: { a: Analysis | undefined; live: LiveState; tab: "answer" | "agent"; setTab: (t: "answer" | "agent") => void }) {
  const running = !!a && ACTIVE.has(a.status);
  const absent = a?.investigation?.verdict === "confirmed_absent";
  const warnings = a?.checks.filter((c) => c.severity === "warning") ?? [];
  return (
    <section aria-label="Insight" className="glass flex min-h-0 flex-col overflow-hidden rounded-xl">
      <div className="flex items-center justify-between border-b hairline px-3 py-2">
        <Segmented label="Insight view" value={tab} onChange={setTab} options={[{ value: "answer", label: "Answer" }, { value: "agent", label: "Agent" }]} />
        {running && <span className="inline-flex items-center gap-1.5 text-2xs text-cyan"><span className="h-1.5 w-1.5 animate-pulse rounded-full bg-cyan" />live</span>}
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto p-4">
        {!a ? <Empty icon={<Sparkles className="h-5 w-5" />} title="No answer yet">Ask a question to see the answer, the agent's reasoning and how the SQL was checked.</Empty>
          : tab === "agent" ? <AgentTrace steps={running ? live.steps : a.steps} live={live} running={running} />
          : a.mode === "analysis" && (running || a.report) ? (
            <div className="space-y-4">
              <div className="flex items-center justify-between gap-2">
                <h3 className="flex items-center gap-2 font-display text-sm font-semibold">Analysis{!running && <VerdictBadge a={a} />}</h3>
                {a.status === "completed" && <FeedbackBar a={a} />}
              </div>
              {running ? <AnalysisProgress nodes={live.nodes} stage={a.stage} /> : (
                <>
                  <NoticeBanner a={a} />
                  <AnalysisReport a={a} />
                  <SuggestionChips a={a} />
                </>
              )}
            </div>
          ) : (
            <div className="space-y-5">
              {a.status === "completed" || (running && live.summaryDraft) ? (
                <div>
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <h3 className="flex items-center gap-2 font-display text-sm font-semibold">{absent ? "No matching data: confirmed" : "Answer"}{!running && <VerdictBadge a={a} />}</h3>
                    {a.status === "completed" && <FeedbackBar a={a} />}
                  </div>
                  {!running && <div className="mb-2"><NoticeBanner a={a} /></div>}
                  <p className={cx("text-[15px] leading-7", running && "thinking-caret")}>{running ? live.summaryDraft : a.summary}</p>
                  {!running && !!a.key_findings.length && <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-muted">{a.key_findings.map((k, i) => <li key={i}>{k}</li>)}</ul>}
                  {!running && <div className="mt-3 empty:hidden"><InsightList items={a.insights} /></div>}
                  {!running && <p className="mt-2 text-2xs text-faint">{a.kind === "revisualize" ? "Re-drawn from the previous answer's data; no new query." : absent ? "Concluded only after checking every filter against the database (evidence below)." : a.summary_source === "computed" ? "Computed from the result (the model's summary had a number not in the data)." : "The numbers in this text match the query result. That doesn't prove the query understood your question: check the SQL if it matters."}</p>}
                </div>
              ) : running ? (
                <div className="space-y-2"><div className="shimmer h-4 w-3/4 rounded bg-surface-2/60" /><div className="shimmer h-4 w-1/2 rounded bg-surface-2/60" /><p className="text-xs text-faint">The answer appears here as soon as the query has run.</p></div>
              ) : (
                <div role="alert" className={cx("rounded-xl border p-3 text-sm", a.status === "rejected_unsafe" ? "border-danger/30 bg-danger/10" : "border-warn/30 bg-warn/10")}>
                  <p className={cx("font-medium", a.status === "rejected_unsafe" ? "text-danger" : "text-warn")}>
                    {a.status === "rejected_unsafe" ? "Blocked before reaching the database" : verdictOf(a)?.label ?? "No confirmed answer"}
                  </p>
                  <p className="mt-1 text-muted">{a.error}</p>
                  {a.status === "needs_clarification" && <div className="mt-3"><SuggestionChips a={a} /></div>}
                </div>
              )}
              {a.investigation && (absent || a.status !== "completed") && <DiagnosisView d={a.investigation} />}
              {!!warnings.length && (
                <div role="note" className="rounded-xl border border-warn/30 bg-warn/10 p-3 text-sm">
                  <p className="flex items-center gap-2 font-medium text-warn"><AlertTriangle className="h-4 w-4" />Kept despite a data-quality warning</p>
                  <ul className="mt-1 list-disc pl-5 text-muted">{warnings.map((w) => <li key={w.code}>{w.message} {w.hint}</li>)}</ul>
                </div>
              )}
              <div id="sql-explanation">
                <h3 className="mb-1.5 font-display text-sm font-semibold">What the SQL does</h3>
                <p className="whitespace-pre-line text-sm text-muted">{a.explanation || "No explanation yet."}</p>
                {!!a.assumptions.length && <ul className="mt-2 list-disc space-y-0.5 pl-5 text-xs text-faint">{a.assumptions.map((x, i) => <li key={i}>{x}</li>)}</ul>}
              </div>
              <div>
                <h3 className="mb-2 font-display text-sm font-semibold">Validation</h3>
                <ul className="space-y-1.5 text-xs">
                  {a.attempts.length ? a.attempts.map((t, i) => (
                    <li key={i} className="flex items-start gap-2">
                      {t.error ? <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warn" /> : <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ok" />}
                      <span className="min-w-0"><span className="font-medium text-ink">{t.stage}</span> <span className="text-muted">{t.error ?? "passed the policy check and ran read-only"}</span></span>
                    </li>
                  )) : <li className="text-muted">{a.status === "rejected_unsafe" ? "Refused before any SQL was written." : "No query attempts yet."}</li>}
                </ul>
              </div>
            </div>
          )}
      </div>
    </section>
  );
}

/* ---------------------------------------------------------------- page */
export default function Studio() {
  const { cid } = useParams();
  const qc = useQueryClient();
  const toast = useToast();
  const conv = useConversation(cid ?? null);
  const selectedDataset = useCurrentDataset();
  const setDataset = useUi((st) => st.setDataset);
  const chatDataset = conv.data?.dataset ?? selectedDataset;
  useEffect(() => { if (conv.data?.dataset && conv.data.dataset !== selectedDataset) setDataset(conv.data.dataset); }, [conv.data?.dataset]);   // eslint-disable-line react-hooks/exhaustive-deps
  const dsInfo = useDataset(chatDataset);
  const { reduced } = useEffects();
  const messages = useMemo(() => conv.data?.messages ?? [], [conv.data]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [insightTab, setInsightTab] = useState<"answer" | "agent">("answer");
  const [view, setView] = useState<"chat" | "workspace" | "insight">("chat");
  const busy = messages.some((m) => ACTIVE.has(m.status));
  const selected = messages.find((m) => m.id === selectedId) ?? messages[messages.length - 1];
  const prevCount = useRef(0);

  useEffect(() => { setSelectedId(null); }, [cid]);
  useEffect(() => {   // a new turn arrived: follow it, and show the live agent view while it runs
    if (messages.length > prevCount.current) {
      setSelectedId(null);
      if (ACTIVE.has(messages[messages.length - 1]?.status)) { setInsightTab("agent"); setView((v) => (v === "chat" ? "workspace" : v)); }
    }
    prevCount.current = messages.length;
  }, [messages]);

  const live = useAgentEvents(selected, () => {
    qc.invalidateQueries({ queryKey: ["conversation", cid] });
    qc.invalidateQueries({ queryKey: ["conversations"] });
    setInsightTab("answer");
  });
  const running = !!selected && ACTIVE.has(selected.status);
  const wasRunning = useRef(false);
  useEffect(() => {   // the answer just arrived (via SSE or the 3 s poll, whichever is first): show it
    if (wasRunning.current && !running) setInsightTab("answer");
    wasRunning.current = running;
  }, [running, selected?.id]);
  const stages = useMemo(() => derivePipeline(selected, running ? live.nodes : [], running ? live.steps : [], running ? live.node : null),
    [selected, running, live.nodes, live.steps, live.node]);

  async function regenerate() {
    if (!selected || !cid || busy) return;
    try {
      await api.send(cid, selected.standalone_question || selected.question);
      await qc.invalidateQueries({ queryKey: ["conversation", cid] });
    } catch (e) { toast({ tone: "danger", title: "Couldn't regenerate", body: errorMessage(e) }); }
  }
  function explain() {
    setInsightTab("answer");
    setView("insight");
    setTimeout(() => document.getElementById("sql-explanation")?.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" }), 60);
  }

  const left = (
    <aside aria-label="Conversation" className={cx("glass flex min-h-0 flex-col overflow-hidden rounded-xl", view !== "chat" && "hidden xl:flex")}>
      <ConversationPicker cid={cid} />
      <ol className="min-h-0 flex-1 space-y-1.5 overflow-y-auto p-2">
        {cid && conv.isLoading ? [0, 1].map((i) => <li key={i} className="shimmer h-20 rounded-xl bg-surface-2/40" />)
          : messages.length ? messages.map((m) => <TurnItem key={m.id} a={m} selected={m.id === selected?.id} onSelect={() => { setSelectedId(m.id); setView("workspace"); }} />)
          : <li><Empty icon={<Sparkles className="h-5 w-5" />} title="Start a conversation">Questions become validated, read-only SQL. Empty results are investigated in the database, not guessed.</Empty></li>}
      </ol>
      <Prompt cid={cid} busy={busy} hasTurns={messages.length > 0} onSent={() => setSelectedId(null)} dataset={chatDataset} examples={dsInfo.data?.examples ?? []} />
    </aside>
  );

  return (
    <div className="-mx-1 flex h-[calc(100dvh-7rem)] min-h-[620px] flex-col gap-3">
      <div className="flex items-center gap-3 xl:hidden">
        <Segmented label="Studio panel" value={view} onChange={setView}
          options={[{ value: "chat", label: "Chat" }, { value: "workspace", label: "SQL & Results" }, { value: "insight", label: "Insight" }]} />
      </div>
      <div className="grid min-h-0 flex-1 gap-3 xl:grid-cols-[290px_minmax(0,1fr)_330px] 2xl:grid-cols-[320px_minmax(0,1fr)_380px]">
        {left}
        <div className={cx("grid min-h-0 gap-3 [grid-template-rows:auto_minmax(200px,0.8fr)_minmax(240px,1fr)]", view !== "workspace" && "hidden xl:grid")}>
          <section aria-label="Processing pipeline" className="glass rounded-xl px-4 py-3">
            <div className="mb-2 flex items-center justify-between">
              <span className="text-2xs font-semibold uppercase tracking-[0.16em] text-faint">Agent pipeline {selected ? `· turn ${selected.turn}` : ""}</span>
              {selected && !running && <span className="text-2xs text-faint">{selected.total_ms !== null ? `${(selected.total_ms / 1000).toFixed(1)} s total` : ""}</span>}
              {running && <span className="text-2xs text-cyan">live from the server</span>}
            </div>
            <Pipeline stages={stages} reduced={reduced} compact />
          </section>
          <SqlPanel a={selected} onRegenerate={() => void regenerate()} onExplain={explain} busy={busy} />
          {selected ? <Workbench key={selected.id} a={selected} /> : (
            <section className="glass grid place-items-center rounded-xl"><Empty title="Results appear here">Tables, charts, raw JSON and execution details for the selected answer.</Empty></section>
          )}
        </div>
        <div className={cx("min-h-0", view !== "insight" ? "hidden xl:flex" : "flex", "flex-col")}>
          <Insight a={selected} live={live} tab={insightTab} setTab={setInsightTab} />
        </div>
      </div>
    </div>
  );
}
