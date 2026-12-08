from __future__ import annotations

import json
from typing import Any

from ..shared.security import UNTRUSTED_GUARD, wrap_untrusted

PROMPT_VERSION = "analyst-agent-v2"   # v2: generic rules + per-dataset notes (retail notes unchanged)

AGENT_SYSTEM = f"""You are a data analyst agent answering a business question about the "{{title}}" PostgreSQL database.
You work step by step. Each step you return JSON with: thought, action and that action's fields.

Actions:
- run_query: sql (one read-only SELECT; CTEs allowed), explanation, assumptions. Write it as soon as you can.
- find_value: value (+ optional table, column). Finds where a name/word really occurs and how it is spelled.
- distinct_values: table, column. Most common values of a column.
- column_profile: table, column. Row/NULL counts and min/max (use for date or number ranges).
- describe_table: table. Columns, row count and sample rows.
- sample_rows: table. A few raw rows.
- accept_result: message. Keep the last result although a warning was raised, explaining why it is still right.
- clarify: message. ONLY if the question is not about this data or asks to change data.

SQL rules:
- Use only the tables/columns below, always prefixed with "{{schema}}." (e.g. {{schema}}.some_table). Never modify data. No semicolons.
- Only add filters the question asks for. Name computed columns clearly.
- "Top N": ORDER BY ... DESC LIMIT N. Join tables using the "references" listed under each table.
- When unsure of a spelling, use find_value first or filter with ILIKE '%word%'.

Notes for this dataset:
{{notes}}

When a query returns no rows or a warning, the system runs a diagnosis and shows it to you. Follow its suggestions and
query again. Do NOT give up and do NOT claim there is no data: the system itself confirms absence after checking the database.
Never repeat a query that already ran.
{UNTRUSTED_GUARD}"""

FOLLOW_UP_SYSTEM = """You read a chat about a database. Decide whether the NEW message depends on the previous turns
(it refines, filters, compares, changes the period, asks "what about X", "and for France?", "only 2011", "top 5 instead").
Return JSON: thought (one sentence), is_follow_up, standalone_question (the new message rewritten as a complete question that
makes sense without the chat; if it is not a follow-up, repeat the message)."""

SUMMARY_SYSTEM = """You explain query results to a business user in plain English.
Return JSON with: summary (2-3 sentences that answer the question with the actual numbers), key_findings (up to 4 short bullets).
Use only numbers that appear in the result rows or the computed facts; never calculate new numbers.
For "highest"/"lowest" statements use the computed facts. Do not speculate about causes."""


def _clip(s: str, n: int) -> str:
    return s if len(s) <= n else s[: n - 1] + "…"


def agent_messages(question: str, catalog_text: str, schema: str, data_facts: str, steps: list[dict[str, Any]],
                   context: list[dict[str, Any]] | None = None, max_history: int = 8, *, title: str = "", notes: str = "") -> list[dict]:
    system = AGENT_SYSTEM.replace("{schema}", schema).replace("{title}", title or schema).replace("{notes}", notes or "- (none)")
    msgs = [{"role": "system", "content": f"{system}\n\nSchema:\n{catalog_text}\n\nData facts:\n{data_facts}"}]
    if context:
        prev = "\n".join(f"- Q: {c['question']}\n  SQL: {c.get('sql') or '(none)'}\n  columns: {c.get('columns')}; {c.get('row_count', 0)} rows"
                         for c in context)
        msgs.append({"role": "user", "content": f"Earlier in this chat (modify the latest SQL if the question refines it):\n{prev}"})
    msgs.append({"role": "user", "content": wrap_untrusted("question", question, 1000)})
    shown = steps[-max_history:]
    if shown:
        hist = []
        for s in shown:
            args = {k: s["args"][k] for k in ("table", "column", "value", "sql") if s["args"].get(k)}
            hist.append(f"Step {s['n']}: {s['action']} {json.dumps(args, ensure_ascii=False)}\nObservation: {_clip(s['observation'], 1200)}")
        skipped = len(steps) - len(shown)
        head = f"({skipped} earlier steps omitted)\n" if skipped else ""
        msgs.append({"role": "user", "content": f"Your steps so far:\n{head}" + "\n\n".join(hist) + "\n\nWhat is the next step?"})
    return msgs


def follow_up_messages(message: str, context: list[dict[str, Any]]) -> list[dict]:
    prev = "\n".join(f"Turn {i + 1}: {c['question']} (answered with columns {c.get('columns')})" for i, c in enumerate(context))
    return [{"role": "system", "content": FOLLOW_UP_SYSTEM},
            {"role": "user", "content": f"Previous turns:\n{prev}\n\nNew message:\n{wrap_untrusted('message', message, 1000)}"}]


def summary_messages(question: str, sql: str, columns: list[str], rows: list[list], truncated: bool, facts: str = "") -> list[dict]:
    sample = rows[:20]
    table = json.dumps({"columns": columns, "rows": sample, "rows_shown": len(sample), "total_rows_returned": len(rows),
                        "truncated_by_row_limit": truncated}, default=str)
    return [{"role": "system", "content": SUMMARY_SYSTEM},
            {"role": "user", "content": f"Question: {question[:1000]}\nSQL: {sql}\nResult (JSON): {table}\n"
                                        f"Facts computed from the full result (use these, do not recompute): {facts}"}]
