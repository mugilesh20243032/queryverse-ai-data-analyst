from __future__ import annotations

import json
from typing import Any

from ..services.memory import memory_text
from ..shared.security import UNTRUSTED_GUARD, wrap_untrusted

# v4: why-questions answered with measurable factors; v3: chat memory with values, not_in_data, purchase counts; v2: dataset notes
PROMPT_VERSION = "analyst-agent-v4"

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
- not_in_data: message. The question needs information that NO table or column holds (e.g. likes or ratings when there is no
  such column). Say what is missing and the closest measure the data does have. Never answer with an unrelated column
  instead (e.g. employees' birth dates when asked for artists' years).

SQL rules:
- Use only the tables/columns below, always prefixed with "{{schema}}." (e.g. {{schema}}.some_table). Never modify data. No semicolons.
- Only add filters the question asks for. Name computed columns clearly.
- "Top N": ORDER BY ... DESC LIMIT N. Join tables using the "references" listed under each table.
- When unsure of a spelling, use find_value first or filter with ILIKE '%word%'.
- "Which artist / customer / product / employee ...": return its name or title (join the table that holds it), not only an id.
- Read the tables the question is about: a question about artists must use the artist data, one about customers the customer data.
- "Bought / purchased / sold / ordered the most", "most popular": count the purchases (number of sale lines, or SUM of the
  quantity), not money, unless the question says revenue, amount, spent or sales value.
- "Famous", "popular", "best", "hit", "most played / listened": there are no such columns. Use the purchase count and say so
  in assumptions; never invent columns like popularity or play_count.
- When the question names specific values (e.g. "(“them” = Iron Maiden: ...)"), filter on them directly
  (WHERE name = 'Iron Maiden') instead of recomputing which ones they were.
- A WITH query only has the columns its SELECT lists: to join or filter on a column later, select it there too.

Notes for this dataset:
{{notes}}

When a query returns no rows or a warning, the system runs a diagnosis and shows it to you. Follow its suggestions and
query again. Do NOT give up and do NOT claim there is no data: the system itself confirms absence after checking the database.
Never repeat a query that already ran.
{UNTRUSTED_GUARD}"""

FOLLOW_UP_SYSTEM = """You read a chat about a database. Earlier turns are listed with the values they returned.
Decide whether the NEW message depends on an earlier turn: it points at earlier results ("these", "them", "by whom?",
"the customer", "that song"), refines or corrects an earlier question ("top 5 instead", "only 2011", "I mean ..."), or asks
more about something an earlier answer named. A complete question about a different subject is NOT a follow-up.
For a follow-up, rewrite it as ONE complete question that makes sense without the chat:
- Replace every reference with the actual values from the earlier answer (names, titles, ids). Example: after "The Trooper
  was purchased the most", "by whom?" becomes "Which customers purchased the track 'The Trooper'?".
- "them" / "those" usually means the things INSIDE the earlier answer. After "Which category has the most products?" answered
  Confections, "list them" becomes "List the products in the Confections category." After "Iron Maiden has the most albums",
  "top 5 songs from them" becomes "What are the top 5 songs by Iron Maiden?". Don't repeat the earlier question.
- But "top 5 of them" / "the others" / "list more" after a ranking asks for MORE of that same ranking: after "Which artist
  has the most albums?" answered Iron Maiden, "list out top 5 of them" becomes "Which 5 artists have the most albums?".
- "list them (out)" / "show them" after a COUNT lists the things that were counted: after "How many superheroes are
  there?" answered 750, "list them out" becomes "List the names of all superheroes."
- "I mean ..." corrects the previous turn: keep its subject and apply the correction. After "List the superheroes"
  was answered with a count, "i mean their names" becomes "List the names of all superheroes."
- If the assistant asked the user to choose ("the assistant asked the user: ... Options: ...") and the new message answers
  it, rewrite the question the assistant asked about with the meaning the user chose. After "Do you mean champions by
  season titles or by points?", "titles" becomes "Which drivers won the most season titles?".
- Keep the user's meaning: don't add filters, metrics or limits they didn't ask for.
- Copy names exactly as they appear in the values, character for character (accents included).
Return JSON: thought (one sentence), is_follow_up, refers_to_turn (the turn number it depends on, 0 if none),
standalone_question (the rewritten question; if it is not a follow-up, repeat the message)."""

WHY_TASK = """This is a WHY question. A database records what happened, not why, so no query can prove a cause. Answer with the
MEASURABLE FACTORS behind it instead, in ONE query with one row per item the question is about and several numeric columns, e.g.
- why a product / customer / country / employee is on top: its number of orders (invoices), units sold, average price, number
  of distinct customers (or countries, products), and the total itself;
- why something grew or fell: the same factors per month or per year, so the change can be seen.
Use the items named in the question (or the earlier answer). Don't re-run the earlier ranking alone: add the factor columns."""

CHART_SYSTEM = """You choose how to visualise a query result for a business user. You get the question, the result's columns
(with their roles) and a few rows, and the charts that are VALID for this data. Pick the ONE chart that answers the question
best: change over time -> line (or bars + line when two measures have different scales); shares of a whole -> donut (few
parts) or treemap (many parts); ranking -> bars; how concentrated a total is -> pareto; spread of values -> histogram or box
plot; two measures against each other -> scatter (bubble when a third measure sizes the points); places -> map.
Return JSON: thought (one sentence), chart (exactly one of the valid options), reason (under 15 words, for the user)."""

SUMMARY_SYSTEM = """You explain query results to a business user in plain English, like an analyst: what the answer is, and
what it means.
Return JSON with: summary (2-3 sentences: first answer the question with the actual numbers, then the most important
computed insight), key_findings (up to 4 short bullets: the computed insights that matter most, in your words).
Use only numbers that appear in the result rows, the computed facts or the computed insights; never calculate new numbers
(no new percentages, differences or ratios: if an insight has the number, use it; otherwise leave it out).
If an insight says a period is incomplete, say so: never describe an incomplete period as a drop.
For "highest"/"lowest" statements use the computed facts. Do not speculate about causes."""


def _clip(s: str, n: int) -> str:
    return s if len(s) <= n else s[: n - 1] + "…"


def agent_messages(question: str, catalog_text: str, schema: str, data_facts: str, steps: list[dict[str, Any]],
                   context: list[dict[str, Any]] | None = None, max_history: int = 8, *, title: str = "", notes: str = "",
                   focus: int | None = None, why: bool = False, redo: str | None = None) -> list[dict]:
    system = AGENT_SYSTEM.replace("{schema}", schema).replace("{title}", title or schema).replace("{notes}", notes or "- (none)")
    msgs = [{"role": "system", "content": f"{system}\n\nSchema:\n{catalog_text}\n\nData facts:\n{data_facts}"}]
    if context:
        msgs.append({"role": "user", "content": "Earlier in this chat (the question may refer to these values):\n"
                                                f"{memory_text(context, focus)}\n"
                                                "If the question refers to earlier results, filter on those exact values (or their ids)."})
    msgs.append({"role": "user", "content": wrap_untrusted("question", question, 1000)})
    if why:
        msgs.append({"role": "user", "content": WHY_TASK})
    if redo:
        msgs.append({"role": "user", "content": redo})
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


def correction_note(message: str) -> str:
    """The user's own words when they said an answer was wrong: the rewritten question can lose what they objected to."""
    return ("The user said the previous answer was wrong. Their words are below: answer what they say they want, not what they say they don't want.\n"
            + wrap_untrusted("user_correction", message, 600))


def redo_note(prev: dict[str, Any]) -> str:
    """The user asked an earlier turn again: tell the agent what that turn answered, so this answer differs."""
    if prev.get("status") == "completed" and prev.get("columns"):
        got = f"it returned {prev.get('row_count') or len(prev.get('rows') or [])} row(s) with columns {', '.join(prev['columns'])}"
        if prev.get("summary"):
            got += f' ("{_clip(prev["summary"], 160)}")'
    else:
        got = f"it ended without an answer ({_clip(prev.get('error') or prev.get('status') or '', 160)})"
    sql = f"\nIts SQL: {_clip(prev['sql'], 400)}" if prev.get("sql") else ""
    head = f"The user already asked this in turn {prev['turn']} and {got}.{sql}\n"
    rows, cols = prev.get("rows") or [], prev.get("columns") or []
    if prev.get("status") == "completed" and len(rows) == 1 and len(cols) == 1:
        return head + ("That was a single count, and asking again means they want the items themselves: return them (their "
                       "names, one row each, ordered). Don't return the count again.")
    if prev.get("status") == "completed":
        return head + ("Asking again means they want to see it again or it wasn't quite what they meant. Answer it again from "
                       "the data (running a query again is fine), returning exactly what the question asks for. It is "
                       "answerable: the earlier turn found it in the data.")
    return head + "Try again with a different query; the earlier attempt didn't answer it."


def follow_up_messages(message: str, context: list[dict[str, Any]], signal: str | None = None) -> list[dict]:
    note = f"\n\nNote: this message {signal}, so it IS a follow-up of an earlier turn." if signal else ""
    return [{"role": "system", "content": FOLLOW_UP_SYSTEM},
            {"role": "user", "content": f"Earlier turns:\n{memory_text(context, with_sql=False)}\n\n"
                                        f"New message:\n{wrap_untrusted('message', message, 1000)}{note}"}]


def chart_messages(question: str, columns: list[str], roles: list[str], rows: list[list], options: dict[str, str], default: str) -> list[dict]:
    cols = ", ".join(f"{c} ({r})" for c, r in zip(columns, roles, strict=False))
    sample = json.dumps(rows[:4], default=str)[:600]
    opts = "\n".join(f"- {k}: {v}" for k, v in options.items())
    return [{"role": "system", "content": CHART_SYSTEM},
            {"role": "user", "content": f"Question: {question[:500]}\nColumns: {cols}\nRows ({len(rows)} in total), first ones: {sample}\n"
                                        f"Valid charts:\n{opts}\nThe rule-based choice is {default}; keep it unless another option "
                                        "fits the question clearly better."}]


def summary_messages(question: str, sql: str, columns: list[str], rows: list[list], truncated: bool, facts: str = "",
                     why: bool = False, insights: str = "") -> list[dict]:
    sample = rows[:20]
    table = json.dumps({"columns": columns, "rows": sample, "rows_shown": len(sample), "total_rows_returned": len(rows),
                        "truncated_by_row_limit": truncated}, default=str)
    system = SUMMARY_SYSTEM + ("\nThis is a WHY question: the data can't show causes. Say which of the measured factors stand out "
                               "(compare the items with each other), as contributing factors, never as proven reasons." if why else "")
    return [{"role": "system", "content": system},
            {"role": "user", "content": f"Question: {question[:1000]}\nSQL: {sql}\nResult (JSON): {table}\n"
                                        f"Facts computed from the full result (use these, do not recompute): {facts}"
                                        + (f"\nInsights computed in code (correct; use their numbers as they are):\n{insights}" if insights else "")}]


ANALYSIS_PLAN_SYSTEM = """You plan a short data analysis. The user asked an open question; split it into 3 to 5 ANGLES:
concrete questions that one SQL query each can answer, and that together answer the user's question.
Good angles for most open questions: the measure over time (per month or year); the breakdown by the main category
(country, product, genre, category, employee...); the top items; customers (how many, top customers' share); two
measures together (revenue and number of orders). Pick the ones that fit the question and this schema.
Each angle question must name the measure and the grouping ("Revenue per month", "Top 10 products by revenue").
If you filter on a year or date, it must lie inside the date range given in the data facts; otherwise don't filter on dates.
Use only tables and columns that exist in the schema. No angle may change data.
Return JSON: thought (one sentence), angles: [{question, purpose (what it shows, a few words)}].
""" + UNTRUSTED_GUARD


def analysis_plan_messages(question: str, catalog_text: str, data_facts: str = "", examples: list[str] | None = None,
                           earlier: str = "") -> list[dict]:
    ex = "\n".join(f"- {e}" for e in (examples or [])[:6])
    return [{"role": "system", "content": ANALYSIS_PLAN_SYSTEM},
            {"role": "user", "content": f"Schema:\n{catalog_text}\n{data_facts}\n"
                                        + (f"Example questions this dataset answers well:\n{ex}\n" if ex else "")
                                        + (f"Earlier in the chat: {earlier[:300]}\n" if earlier else "")
                                        + wrap_untrusted("question", question, 1000)}]


REPORT_SYSTEM = """You write a short analysis report for a business user from several query results (the ANGLES).
Return JSON:
  headline: 2 sentences that answer the user's question with the most important numbers.
  findings: 3 to 6 findings, each {text, angle}: one sentence with its numbers, and the number of the angle it comes from.
  caveats: things that limit the conclusions (incomplete periods, unidentified customers, small numbers); may be empty.
  next_questions: up to 3 follow-up questions worth asking next.
Use only numbers that appear in an angle's rows or its computed insights, and cite that angle. Never calculate new numbers.
If an insight says a period is incomplete, say so; never describe an incomplete period as a drop.
Do not claim causes: the data shows what happened and how things relate, not why."""


def report_messages(question: str, sections: list[dict[str, Any]], why: bool = False) -> list[dict]:
    parts = []
    for i, s in enumerate(sections, 1):
        if s.get("status") != "completed":
            parts.append(f"ANGLE {i}: {s['question']} -- no result ({s.get('error') or s.get('status')})")
            continue
        rows = json.dumps({"columns": s["columns"], "rows": s["rows"][:12], "row_count": s["row_count"]}, default=str)
        ins = "\n".join(f"  - {x['text']}" for x in s.get("insights") or [])
        parts.append(f"ANGLE {i}: {s['question']}\nResult: {rows}\nComputed insights:\n{ins or '  (none)'}")
    system = REPORT_SYSTEM + ("\nThe user asked WHY: present the measured factors that stand out, never as proven reasons." if why else "")
    return [{"role": "system", "content": system},
            {"role": "user", "content": wrap_untrusted("question", question, 1000) + "\n\n" + "\n\n".join(parts)}]


MEANING_SYSTEM = """You check that a database query answers the user's question. You get the question, a description of the
query that was built from its SQL by code (so it is exact: trust it about what the query does), and the first result rows.
Compare WHAT the question asks for with WHAT the query returns:
- the things listed: if the question asks for drivers, the result must show drivers (their names), not teams; customers, not
  countries; songs, not albums;
- the measure: "most titles" is not "most points"; "number of orders" is not "revenue";
- the scope: "all" must not be cut to a top few; "in 2011" must be filtered on 2011; "top 3" must keep 3;
- a join marked NOT A REAL RELATIONSHIP pairs unrelated rows: the result is wrong (mismatch).
Answer:
- matches: the query answers the question as asked (small differences in wording or extra helpful columns are fine);
- mismatch: it answers a different question. Say what differs (problem) and what the query must change (fix_hint);
- ambiguous: ONLY when the question itself has two or more reasonable meanings in this data and they give different
  answers ("champions" = most season titles or most points? "best customer" = most revenue or most orders?). Then write
  one short question for the user (question_for_user) and 2-3 readings: each a complete question with one meaning, the
  most likely one first. A question that is clear is never ambiguous, even if the query got it wrong.
Return JSON: thought (one sentence), verdict, problem, fix_hint, question_for_user, readings.
""" + UNTRUSTED_GUARD


def meaning_messages(question: str, description: str, columns: list[str], rows: list[list], row_count: int) -> list[dict]:
    sample = json.dumps({"columns": columns, "first_rows": rows[:5], "row_count": row_count}, default=str)[:1200]
    return [{"role": "system", "content": MEANING_SYSTEM},
            {"role": "user", "content": f"Question:\n{wrap_untrusted('question', question, 1000)}\n\n"
                                        f"What the query does (built from the SQL by code):\n"
                                        f"{wrap_untrusted('query_description', description, 3000)}\n\n"
                                        f"Result:\n{wrap_untrusted('result', sample, 1400)}"}]
