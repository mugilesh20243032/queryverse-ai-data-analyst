import { motion } from "framer-motion";
import { AlertTriangle, Brain, Check, Database, FileCheck2, Play, Sparkles, Wand2, X, type LucideIcon } from "lucide-react";
import { cx } from "../shared";
import type { Stage, StageState } from "../lib/pipeline";

const ICON: Record<string, LucideIcon> = { intent: Brain, schema: Database, generate: Wand2, validate: FileCheck2, execute: Play, results: Sparkles };
const TONE: Record<StageState, string> = {
  pending: "border-line text-faint", active: "border-cyan/60 text-cyan shadow-glow-cyan", done: "border-ok/40 text-ok",
  warn: "border-warn/50 text-warn", failed: "border-danger/50 text-danger", skipped: "border-line/50 text-faint/60",
};
const LABEL: Record<StageState, string> = { pending: "waiting", active: "in progress", done: "done", warn: "retrying", failed: "stopped", skipped: "skipped" };

function Badge({ s }: { s: StageState }) {
  if (s === "done") return <Check className="h-3 w-3" />;
  if (s === "failed") return <X className="h-3 w-3" />;
  if (s === "warn") return <AlertTriangle className="h-3 w-3" />;
  return null;
}

/** The six-stage processing view. Every state comes from real server events; nothing advances on a timer. */
const SHORT: Record<string, string> = { intent: "Intent", schema: "Schema", generate: "Generate", validate: "Validate", execute: "Execute", results: "Results" };

export function Pipeline({ stages, orientation = "horizontal", reduced, compact }: { stages: Stage[]; orientation?: "horizontal" | "vertical"; reduced?: boolean; compact?: boolean }) {
  const vertical = orientation === "vertical";
  return (
    <ol aria-label="Processing pipeline" className={cx(vertical ? "space-y-0" : "grid grid-cols-3 gap-y-4 sm:grid-cols-6")}>
      {stages.map((s, i) => {
        const Icon = ICON[s.id] ?? Sparkles;
        const next = stages[i + 1];
        const flowing = s.state === "done" && next && (next.state === "active" || next.state === "warn");
        return (
          <li key={s.id} className={cx("relative", vertical ? "flex gap-3 pb-5 last:pb-0" : "flex flex-col items-center px-1 text-center")}
            aria-label={`${s.label}: ${LABEL[s.state]}. ${s.detail}`}>
            {next && (vertical ? (
              <span aria-hidden className={cx("absolute left-[19px] top-10 h-[calc(100%-2.5rem)] w-px", s.state === "done" ? "bg-ok/40" : "bg-line")} />
            ) : (
              <svg aria-hidden className="absolute left-[calc(50%+24px)] top-5 hidden h-1 w-[calc(100%-48px)] sm:block" preserveAspectRatio="none" viewBox="0 0 100 2">
                <line x1="0" y1="1" x2="100" y2="1" stroke={s.state === "done" ? "#34D399" : "#24334d"} strokeWidth="2" strokeOpacity={s.state === "done" ? 0.5 : 1} />
                {flowing && !reduced && <line x1="0" y1="1" x2="100" y2="1" stroke="#37D5F2" strokeWidth="2" className="flow-line" />}
              </svg>
            ))}
            <span className={cx("relative grid h-10 w-10 shrink-0 place-items-center rounded-xl border bg-surface transition-[border-color,color,box-shadow] duration-300", TONE[s.state])}>
              {s.state === "active" && !reduced && (
                <motion.span aria-hidden className="absolute inset-0 rounded-xl border border-cyan/50" animate={{ scale: [1, 1.25], opacity: [0.7, 0] }}
                  transition={{ duration: 1.4, repeat: Infinity, ease: "easeOut" }} />
              )}
              <Icon className="h-[18px] w-[18px]" />
              <span className={cx("absolute -right-1.5 -top-1.5 grid h-4 w-4 place-items-center rounded-full", s.state === "done" && "bg-ok text-bg", s.state === "failed" && "bg-danger text-bg", s.state === "warn" && "bg-warn text-bg")}>
                <Badge s={s.state} />
              </span>
            </span>
            <div className={cx(vertical ? "min-w-0 pt-0.5" : "mt-2 w-full")}>
              <div className={cx("text-xs font-semibold", s.state === "pending" || s.state === "skipped" ? "text-faint" : "text-ink")} title={s.label}>{compact ? SHORT[s.id] ?? s.label : s.label}</div>
              <div className={cx("text-2xs text-faint", !vertical && (compact ? "hidden 2xl:line-clamp-1 2xl:block" : "hidden sm:line-clamp-2 sm:block"))} title={s.detail}>
                {s.state === "active" ? <span className="text-cyan">{LABEL.active}…</span> : s.detail}
                {!!s.ms && s.state !== "active" && <span className="tabular-nums"> · {(s.ms / 1000).toFixed(1)} s</span>}
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
