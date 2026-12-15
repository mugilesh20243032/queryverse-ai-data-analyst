import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { cx, errorMessage, useToast } from "../shared";
import { api } from "../services/api";
import type { Analysis } from "../types/api";

export type Tone = "ok" | "info" | "warn" | "danger";
export interface Verdict { label: string; tone: Tone; detail: string }

/** What kind of answer this is, in plain words: answered, answered with assumptions, a "why" the data can only
 *  partly support, a question too vague to run, or information the data doesn't hold. Null while running. */
export function verdictOf(a: Analysis): Verdict | null {
  if (a.status === "completed") {
    if (a.investigation?.verdict === "confirmed_absent") {
      return { label: "No matching data", tone: "warn", detail: "Every filter was checked against the database before concluding." };
    }
    if (a.answer_type === "analysis" || a.mode === "analysis") {
      const n = (a.sections ?? []).filter((s) => s.status === "completed").length;
      return { label: `Analysis: ${n} angle${n === 1 ? "" : "s"}`, tone: "info", detail: "Answered from several separate queries; each finding names the angle it rests on." };
    }
    if (a.answer_type === "why") {
      return { label: "Why: measurable factors only", tone: "info", detail: "The data records what happened, not why. These figures explain it; they don't prove a cause." };
    }
    if (a.assumptions.length) {
      return { label: "Answered with assumptions", tone: "ok", detail: "The question left something open; the assumptions under the SQL say how it was read." };
    }
    return { label: "Answered", tone: "ok", detail: "Answered directly from the data." };
  }
  if (a.status === "needs_clarification") {
    if (a.error_code === "ask_user") {
      return { label: "Needs your choice", tone: "info", detail: "The question can be read more than one way. Pick what you meant; the first option is the best guess." };
    }
    if (a.answer_type === "vague" || a.error_code === "vague") {
      return { label: "Too vague: pick one", tone: "warn", detail: "The question doesn't say what to measure, so no query was run." };
    }
    if (a.error_code === "not_in_data") {
      return { label: "Not in the data", tone: "warn", detail: "The dataset doesn't record this, so it can't be answered here." };
    }
    return { label: "Not about this dataset", tone: "warn", detail: "Ask about the tables in this dataset." };
  }
  if (a.status === "rejected_unsafe") return { label: "Blocked", tone: "danger", detail: "Refused before reaching the database." };
  if (a.status === "failed") return { label: "No confirmed answer", tone: "danger", detail: "The agent couldn't produce a verified result." };
  return null;
}

const TONE: Record<Tone, string> = {
  ok: "border-ok/30 bg-ok/10 text-ok", info: "border-cyan/30 bg-cyan/10 text-cyan",
  warn: "border-warn/30 bg-warn/10 text-warn", danger: "border-danger/30 bg-danger/10 text-danger",
};

export function VerdictBadge({ a, className }: { a: Analysis; className?: string }) {
  const v = verdictOf(a);
  if (!v) return null;
  return (
    <span data-testid="verdict" title={v.detail}
      className={cx("inline-flex items-center rounded-full border px-2 py-0.5 text-2xs font-medium", TONE[v.tone], className)}>{v.label}</span>
  );
}

/** A caveat that goes with the answer (for "why" questions: the data shows factors, not causes). */
export function NoticeBanner({ a }: { a: Analysis }) {
  if (a.status !== "completed" || !a.notice) return null;
  return <p role="note" data-testid="notice" className="rounded-lg border border-cyan/30 bg-cyan/10 px-3 py-2 text-sm text-ink">{a.notice}</p>;
}

/** Questions the agent suggests instead (for a vague question, or one the data can't answer). One click asks it. */
export function SuggestionChips({ a }: { a: Analysis }) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const toast = useToast();
  const [busy, setBusy] = useState<string | null>(null);
  const items = a.suggestions ?? [];
  if (!items.length || a.status === "running" || a.status === "queued") return null;
  async function ask(q: string) {
    setBusy(q);
    try {
      if (a.conversation_id) {
        await api.send(a.conversation_id, q);
        await qc.invalidateQueries({ queryKey: ["conversation", a.conversation_id] });
        qc.invalidateQueries({ queryKey: ["conversations"] });
      } else {
        const r = await api.ask(q, a.dataset);
        navigate(`/app/agents/${r.id}`);
      }
    } catch (e) {
      toast({ tone: "danger", title: "Couldn't ask", body: errorMessage(e) });
    } finally {
      setBusy(null);
    }
  }
  return (
    <div>
      <p className="mb-1.5 text-xs font-medium text-muted">
        {a.status === "completed" ? "Related questions" : a.error_code === "ask_user" ? "Pick what you meant" : "Try one of these instead"}
      </p>
      <div className="flex flex-wrap gap-1.5" data-testid="suggestions">
        {items.map((s, i) => (
          <button key={s} type="button" disabled={!!busy} onClick={() => void ask(s)} data-best-guess={a.error_code === "ask_user" && i === 0 ? "" : undefined}
            className={cx("ring-focus rounded-full border hairline bg-surface/50 px-2.5 py-1 text-left text-xs text-muted transition-colors hover:border-accent/40 hover:text-ink disabled:opacity-60",
              busy === s && "border-accent/40 text-ink")}>
            {s}{a.error_code === "ask_user" && i === 0 && <span className="ml-1.5 text-2xs text-accent">best guess</span>}
          </button>
        ))}
      </div>
    </div>
  );
}
