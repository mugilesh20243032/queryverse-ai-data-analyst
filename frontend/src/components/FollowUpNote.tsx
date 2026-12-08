import { cx } from "../shared";
import type { Analysis } from "../types/api";

/** How a chat message was read: the rewritten question and the earlier turn it builds on. */
export function FollowUpNote({ a, className }: { a: Analysis; className?: string }) {
  const rewritten = !!a.standalone_question && a.standalone_question !== a.question;
  const from = a.context_turns?.length ? a.context_turns : [];
  if (!rewritten && !from.length) return null;
  return (
    <p className={cx("text-2xs text-faint", className)}>
      {rewritten && <>understood as “{a.standalone_question}”</>}
      {rewritten && !!from.length && " · "}
      {!!from.length && <span className="text-accent/80">{a.kind === "revisualize" ? "redrawn from" : "uses the answer to"} turn {from.join(", ")}</span>}
    </p>
  );
}
