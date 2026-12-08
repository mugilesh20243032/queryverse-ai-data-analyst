import { useEffect, useMemo, useRef, useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type HistoryQuery } from "../services/api";
import { useUi } from "../lib/store";
import type { AgentEvent, AgentStep, Analysis } from "../types/api";

export const ACTIVE = new Set(["queued", "running"]);
export const TERMINAL = new Set(["completed", "needs_clarification", "rejected_unsafe", "failed"]);

export const useHealth = () => useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: 30_000, retry: false });
/** Most recent analyses (the API caps a page at 200). Used for dashboard metrics, notifications and pickers. */
export const useRecent = (limit = 200) => useQuery({ queryKey: ["history", { limit, recent: true }], queryFn: () => api.history({ limit }), refetchInterval: 20_000 });
export const useDatasets = () => useQuery({ queryKey: ["datasets"], queryFn: api.datasets, staleTime: 60_000 });

/** The selected dataset, falling back to the server's default if the stored one isn't served (anymore). */
export function useCurrentDataset(): string {
  const chosen = useUi((s) => s.dataset);
  const list = useDatasets();
  if (!list.data) return chosen;
  return list.data.some((d) => d.id === chosen) ? chosen : list.data.find((d) => d.default)?.id ?? list.data[0]?.id ?? chosen;
}

export function useDataset(dataset?: string) {
  const cur = useCurrentDataset();
  const ds = dataset ?? cur;
  return useQuery({ queryKey: ["dataset", ds], queryFn: () => api.dataset(ds), staleTime: Infinity });
}
export function useSchema(dataset?: string) {
  const cur = useCurrentDataset();
  const ds = dataset ?? cur;
  return useQuery({ queryKey: ["schema", ds], queryFn: () => api.schema(ds), staleTime: Infinity });
}
export const useHistory = (q: HistoryQuery) => useQuery({ queryKey: ["history", q], queryFn: () => api.history(q), placeholderData: keepPreviousData });

/** Polls while running (fallback for SSE; also the source of the final result). */
export const useAnalysis = (id: string | null) =>
  useQuery({
    queryKey: ["analysis", id],
    queryFn: () => api.analysis(id!),
    enabled: !!id,
    refetchInterval: (q) => (q.state.data && ACTIVE.has(q.state.data.status) ? 2000 : false),
  });

export const useConversations = (q?: string) =>
  useQuery({ queryKey: ["conversations", q ?? ""], queryFn: () => api.conversations(q), placeholderData: keepPreviousData });

export const useConversation = (id: string | null) =>
  useQuery({
    queryKey: ["conversation", id],
    queryFn: () => api.conversation(id!),
    enabled: !!id,
    refetchInterval: (q) => (q.state.data?.messages.some((m) => ACTIVE.has(m.status)) ? 3000 : false),
  });

export function useFeedback(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { rating: 1 | -1; comment?: string }) => api.feedback(id, v.rating, v.comment),
    onSuccess: (a) => { qc.setQueryData(["analysis", id], a); qc.invalidateQueries({ queryKey: ["history"] }); },
  });
}

export function useSetChart(a: Analysis) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (type: string) => api.setChart(a.id, type),
    onSuccess: (x) => {
      qc.setQueryData(["analysis", a.id], x);
      if (a.conversation_id) qc.invalidateQueries({ queryKey: ["conversation", a.conversation_id] });
    },
  });
}

export interface LiveState {
  steps: AgentStep[];
  /** The model's reasoning for the step it is working on now, as it streams. */
  thinking: { step: number; text: string; action?: string; done: boolean } | null;
  context: string | null;              // how a follow-up was understood
  summaryDraft: string | null;         // the answer text while it streams
  node: string | null;                 // graph node currently running
  /** Every node event in order (start/finish, duration): the source for pipeline stages and the monitor's timeline. */
  nodes: AgentEvent[];
  events: AgentEvent[];
  connection: "connecting" | "open" | "done" | "error";
}

/** Server-sent events of one analysis: node starts, streamed thoughts, completed steps, final status. */
export function useAgentEvents(a: Analysis | undefined, onFinished?: () => void, replay = false): LiveState {
  const [events, setEvents] = useState<AgentEvent[]>([]);
  const [connection, setConnection] = useState<LiveState["connection"]>("connecting");
  const cb = useRef(onFinished);
  cb.current = onFinished;
  const id = a?.id;
  const live = !!a && (replay || !TERMINAL.has(a.status));

  useEffect(() => {
    if (!id || !live) return;
    setEvents([]);
    setConnection("connecting");
    const es = new EventSource(api.eventsUrl(id));
    const seen = new Set<number>();
    const onAny = (msg: MessageEvent) => {
      try {
        const e = JSON.parse(msg.data) as AgentEvent;
        if (typeof e.seq === "number") {
          if (seen.has(e.seq)) return;
          seen.add(e.seq);
        }
        setEvents((xs) => [...xs, e]);
        if (e.type === "status") cb.current?.();
      } catch { /* ignore a malformed frame */ }
    };
    es.onopen = () => setConnection("open");
    for (const t of ["node", "thought", "step", "status"]) es.addEventListener(t, onAny as EventListener);
    es.addEventListener("done", () => { setConnection("done"); es.close(); cb.current?.(); });
    es.addEventListener("timeout", () => { setConnection("error"); es.close(); });
    es.onerror = () => { if (es.readyState === EventSource.CLOSED) setConnection((s) => (s === "done" ? s : "error")); };
    return () => es.close();
  }, [id, live]);

  return useMemo(() => reduceEvents(events, connection), [events, connection]);
}

export function reduceEvents(events: AgentEvent[], connection: LiveState["connection"] = "open"): LiveState {
  const steps: AgentStep[] = [];
  let thinking: LiveState["thinking"] = null;
  let context: string | null = null;
  let summaryDraft: string | null = null;
  let node: string | null = null;
  const nodes: AgentEvent[] = [];
  for (const e of events) {
    if (e.type === "node") nodes.push(e);
    if (e.type === "node") node = e.status === "running" ? e.node ?? null : node === e.node ? null : node;
    else if (e.type === "step" && e.step && typeof e.step === "object") {
      steps.push(e.step);
      if (thinking && thinking.step === e.step.n) thinking = null;
    } else if (e.type === "thought") {
      if (e.phase === "context") context = e.text ?? context;
      else if (e.phase === "explain") summaryDraft = e.text ?? summaryDraft;
      else if (typeof e.step === "number" && !steps.some((s) => s.n === e.step)) {
        thinking = { step: e.step, text: e.text ?? "", action: e.action, done: e.status === "done" };
      }
    }
  }
  return { steps, thinking, context, summaryDraft, node, nodes, events, connection };
}
