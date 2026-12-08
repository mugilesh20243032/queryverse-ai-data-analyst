"""Chat memory: what the agent remembers about earlier turns of a conversation.

A follow-up like "by whom?" or "which year do these artists belong to?" can only be resolved from the earlier ANSWERS, not
just the earlier questions. Each turn is remembered with the question as it was understood, how it ended, the SQL, and the
values it returned (a few rows); older turns are kept to a one-line gist so a small model isn't flooded.

The rows come from the stored result, so the memory never contains anything the database didn't return.
"""
from __future__ import annotations

from typing import Any

from ..db.models import Analysis

MEMORY_TURNS = 6          # turns loaded from the conversation (completed, failed or "not in the data")
DETAILED_TURNS = 3        # the most recent turns (and the one a follow-up points at) are shown with their values
ROWS_SHOWN = 5
REMEMBERED = ("completed", "failed", "needs_clarification")


def turn_memory(a: Analysis) -> dict[str, Any]:
    """One remembered turn. `rows` keeps the full stored result (re-drawing a chart needs it); prompts show a few rows."""
    return {"turn": a.turn, "question": a.question, "understood": a.standalone_question or a.question, "status": a.status,
            "kind": a.kind, "sql": a.sql, "columns": a.columns, "types": a.column_types, "rows": a.rows, "row_count": a.row_count,
            "truncated": a.truncated, "explanation": a.explanation, "summary": a.summary, "error": a.error,
            "chart": (a.chart or {}).get("type")}


def _cell(v: Any, n: int = 48) -> str:
    s = "NULL" if v is None else str(v)
    return s if len(s) <= n else s[: n - 1] + "…"


def _clip(s: str | None, n: int) -> str:
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def last_answered(context: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The most recent turn that returned data (what "show it as a pie" or "them" usually means)."""
    return next((c for c in reversed(context) if c.get("status") == "completed" and c.get("columns")), None)


def _outcome(c: dict[str, Any]) -> str:
    if c["status"] == "completed":
        return f"answered, {c.get('row_count', 0)} row(s)" if c.get("row_count") else "answered: no matching data"
    if c["status"] == "needs_clarification":
        return f"not answerable from the data: {_clip(c.get('error'), 160)}"
    return "failed, no answer"


def _detail(c: dict[str, Any], with_sql: bool) -> str:
    lines = [f"Turn {c['turn']}: \"{_clip(c['question'], 200)}\""]
    if c.get("understood") and c["understood"] != c["question"]:
        lines.append(f"  understood as: \"{_clip(c['understood'], 200)}\"")
    lines.append(f"  outcome: {_outcome(c)}")
    if c["status"] == "completed" and c.get("summary"):
        lines.append(f"  answer: {_clip(c['summary'], 260)}")
    if c["status"] == "completed" and c.get("columns") and c.get("rows"):
        shown = c["rows"][:ROWS_SHOWN]
        lines.append(f"  values (columns {', '.join(c['columns'])}):")
        lines += [f"    - {' | '.join(_cell(v) for v in r)}" for r in shown]
        more = (c.get("row_count") or len(c["rows"])) - len(shown)
        if more > 0:
            lines.append(f"    (+{more} more rows)")
    if with_sql and c.get("sql"):
        lines.append(f"  SQL: {_clip(c['sql'], 600)}")
    return "\n".join(lines)


def memory_text(context: list[dict[str, Any]], focus: int | None = None, with_sql: bool = True) -> str:
    """Earlier turns, oldest first. The last DETAILED_TURNS (and the `focus` turn) carry their values; older ones a gist."""
    if not context:
        return ""
    detailed = {c["turn"] for c in context[-DETAILED_TURNS:]} | ({focus} if focus else set())
    out = []
    for c in context:
        if c["turn"] in detailed:
            out.append(_detail(c, with_sql))
        else:
            gist = f" -> {_clip(c.get('summary'), 120)}" if c["status"] == "completed" and c.get("summary") else ""
            out.append(f"Turn {c['turn']}: \"{_clip(c['understood'], 160)}\" ({_outcome(c)}){gist}")
    return "\n".join(out)
