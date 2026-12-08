import type { AgentEvent, AgentStep, Analysis } from "../types/api";

export type StageState = "pending" | "active" | "done" | "warn" | "failed" | "skipped";
export interface Stage { id: string; label: string; detail: string; state: StageState; ms?: number; count?: number }

/** The six stages shown in the UI, mapped onto the agent's real graph:
 *  intent = contextualize · schema = inspect_schema · generate = plan · validate/execute = the policy check and the
 *  read-only run inside `act` (read from each step's data, never assumed) · results = explain_results / revisualize. */
export const STAGES: { id: string; label: string }[] = [
  { id: "intent", label: "Understanding intent" }, { id: "schema", label: "Retrieving schema" }, { id: "generate", label: "Generating SQL" },
  { id: "validate", label: "Validating SQL" }, { id: "execute", label: "Executing query" }, { id: "results", label: "Preparing results" },
];

const sum = (xs: (number | undefined)[]) => xs.reduce<number>((a, b) => a + (b ?? 0), 0);

export function derivePipeline(a: Analysis | undefined, nodes: AgentEvent[], liveSteps: AgentStep[], activeNode: string | null): Stage[] {
  const terminal = !!a && !["queued", "running"].includes(a.status);
  const steps = liveSteps.length ? liveSteps : a?.steps ?? [];
  const fin = (n: string) => nodes.filter((e) => e.node === n && e.status !== "running");
  const ran = (n: string) => nodes.some((e) => e.node === n);
  const nodeState = (n: string): StageState => {
    if (activeNode === n) return "active";
    const f = fin(n);
    if (f.some((e) => e.status === "failed")) return "failed";
    return f.length ? "done" : "pending";
  };
  const queries = steps.filter((s) => s.action === "run_query");
  const validated = queries.filter((s) => !!s.data?.sql);
  const blocked = queries.find((s) => s.status === "blocked");
  const executed = queries.filter((s) => typeof s.data?.row_count === "number");
  const last = queries[queries.length - 1];
  const revis = a?.kind === "revisualize" || ran("revisualize");
  const refused = a?.status === "rejected_unsafe" && !queries.length;

  // with no event history (an old answer loaded from the database), fall back to the stored outcome
  const noEvents = nodes.length === 0;
  const stage = (id: string): Stage => {
    const base = STAGES.find((s) => s.id === id)!;
    switch (id) {
      case "intent": {
        const st = refused ? "failed" : noEvents ? (terminal ? "done" : "pending") : nodeState("contextualize");
        return { ...base, state: st, detail: refused ? "Refused: not a read-only question" : a?.kind === "follow_up" ? "Follow-up rewritten as a full question" : revis ? "Chart change: no new query" : "New question", ms: sum(fin("contextualize").map((e) => e.duration_ms)) };
      }
      case "schema":
        if (revis || refused) return { ...base, state: "skipped", detail: "Not needed" };
        return { ...base, state: noEvents ? (terminal ? "done" : "pending") : nodeState("inspect_schema"), detail: "Tables, columns and relationships", ms: sum(fin("inspect_schema").map((e) => e.duration_ms)) };
      case "generate": {
        if (revis || refused) return { ...base, state: "skipped", detail: "Not needed" };
        const plans = fin("plan");
        const st: StageState = activeNode === "plan" ? "active" : noEvents ? (queries.length ? "done" : terminal ? "skipped" : "pending") : plans.length ? "done" : "pending";
        return { ...base, state: st, detail: queries.length ? `${queries.length} quer${queries.length === 1 ? "y" : "ies"} drafted · ${steps.length} step${steps.length === 1 ? "" : "s"}` : "Model choosing the next action", ms: sum(plans.map((e) => e.duration_ms)), count: plans.length };
      }
      case "validate": {
        if (revis || refused) return { ...base, state: "skipped", detail: "Not needed" };
        if (blocked) return { ...base, state: "failed", detail: "Blocked by the security policy" };
        if (!queries.length) return { ...base, state: activeNode === "act" ? "active" : terminal ? "skipped" : "pending", detail: "Waiting for a query" };
        const rejected = queries.length - validated.length;
        return { ...base, state: last && !last.data?.sql ? (terminal ? "failed" : "warn") : "done", detail: `${validated.length} passed${rejected ? ` · ${rejected} rejected and rewritten` : ""}` };
      }
      case "execute": {
        if (revis || refused || blocked) return { ...base, state: "skipped", detail: "Not run" };
        if (!executed.length) return { ...base, state: activeNode === "act" && validated.length ? "active" : terminal ? "skipped" : "pending", detail: "Read-only role, timeout, row cap" };
        const lastEx = executed[executed.length - 1];
        const empty = lastEx.status === "empty";
        const proven = lastEx.status === "confirmed_absent";
        return { ...base, state: empty && !terminal ? "warn" : "done", ms: sum(executed.map((s) => s.data.duration_ms as number | undefined)),
          detail: proven ? "No rows: absence proven in the database" : empty ? "Empty result: investigating the data" : `${lastEx.data.row_count} row${lastEx.data.row_count === 1 ? "" : "s"} returned` };
      }
      default: {
        const n = revis ? "revisualize" : "explain_results";
        const st: StageState = activeNode === n ? "active" : terminal ? (a?.status === "completed" ? "done" : a?.status === "failed" ? "failed" : "skipped") : noEvents ? "pending" : nodeState(n);
        return { ...base, state: st, detail: a?.status === "completed" ? `Chart: ${(a.chart?.type ?? "table").replace("_", " ")}` : a?.status === "failed" ? "No confirmed answer" : "Summary checked against the data", ms: sum(fin(n).map((e) => e.duration_ms)) };
      }
    }
  };
  return STAGES.map((s) => stage(s.id));
}
