"""Agentic analyst workflow (LangGraph).

    START -> contextualize -> (revisualize -> END)
                           -> inspect_schema -> plan <-> act -> explain_results -> END

- contextualize: in a chat, decides whether the message is a chart change ("show it as a pie"; no query), a follow-up
  (rewritten into a standalone question, with the previous SQL as context) or a new question.
- plan: the model picks ONE action (run a query or inspect the data: find_value, distinct_values, column_profile,
  describe_table, sample_rows). Its `thought` is streamed to the UI while it is being generated.
- act: runs the action. Queries are validated (policy) and executed read-only, then checked:
    * empty / all-NULL  -> a deterministic diagnosis takes the query apart filter by filter and searches the database for
                           the values; the agent must retry with what it found. Only a PROVEN absence ends the search
                           ("confirmed_absent", with the evidence).
    * warnings (cancellations in totals, guest customers...) -> one chance to fix or explicitly accept.
- Budgets (steps, query attempts, wall time) bound the loop. Unsafe SQL is never retried: it stops as rejected_unsafe.
"""
from __future__ import annotations

import json
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import wraps
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ..db.models import Analysis
from ..db.session import session_scope
from ..schemas.agent import AgentStep, FollowUp, ResultSummary
from ..services import events
from ..services.charts import choose_chart, revisualize_request
from ..services.data_tools import DataTools, Observation, ToolError
from ..services.intent import unsafe_request
from ..services.investigation import Diagnoser, check_result
from ..services.query_executor import QueryError, QueryExecutor
from ..services.schema_inspector import Catalog
from ..services.sql_validator import validate_sql
from ..services.summary_guard import compute_facts, facts_text, fallback_summary, summary_is_grounded
from ..shared.errors import AppError
from ..shared.llm import LLMClient, LLMResult
from . import prompts

# Stop immediately on these: they try to change data, run server functions or escape the dataset. Reading a system catalog
# (information_schema, pg_*) is still refused, but as a fixable mistake: small models reach for it to look up column names.
UNSAFE_RULES = {"not_read_only", "denied_function", "schema_not_allowed", "multiple_statements"}
NODES = [("contextualize", "Read the conversation"), ("inspect_schema", "Inspect schema"), ("plan", "Think"),
         ("act", "Act on the database"), ("revisualize", "Redraw chart"), ("explain_results", "Explain results")]
INSPECT_ACTIONS = {"find_value", "distinct_values", "column_profile", "describe_table", "sample_rows"}
STRICT_WARNINGS = {"cancellations_included"}


def query_tables(sql_text: str, catalog: Catalog) -> tuple[list[str], dict[str, str]]:
    """Catalog tables a query reads (in order) and its alias -> table map. Empty when the SQL doesn't parse."""
    import sqlglot
    from sqlglot import exp
    try:
        tree = sqlglot.parse_one(sql_text, read="postgres")
    except Exception:   # noqa: BLE001 - a hint is best effort
        return [], {}
    ctes = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    tables: list[str] = []
    alias: dict[str, str] = {}
    for t in tree.find_all(exp.Table):
        name = t.name.lower()
        if name in ctes or name not in catalog.tables:
            continue
        if name not in tables:
            tables.append(name)
        alias[(t.alias or name).lower()] = name
    return tables, alias


def column_usage(sql_text: str, catalog: Catalog, alias: dict[str, str], names: set[str]) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    """table -> columns the query reads from it, and table -> columns (among `names`) it wrongly expects in it."""
    import sqlglot
    from sqlglot import exp
    used: dict[str, set[str]] = {}
    missing: dict[str, set[str]] = {}
    try:
        cols = list(sqlglot.parse_one(sql_text, read="postgres").find_all(exp.Column))
    except Exception:   # noqa: BLE001 - a hint is best effort
        return used, missing
    for c in cols:
        t = alias.get((c.table or "").lower())
        if not t:
            continue
        name = c.name.lower()
        if name in {x.name for x in catalog.tables[t].columns}:
            used.setdefault(t, set()).add(name)
        elif name in names:
            missing.setdefault(t, set()).add(name)
    return used, missing


def _substitute(a: str, b: str, catalog: Catalog, used: dict[str, set[str]]) -> str:
    """For a fan-out pair: another table that has what the query reads from `a` and links to `b` for real."""
    links = catalog.links()
    keys = {c for nb in links.get(a, {}).values() for c, _, _ in nb}
    want = used.get(a, set()) - keys - {c.name for c in catalog.tables[b].columns}
    if not want:
        return ""
    for u in catalog.tables:
        if u in (a, b) or not want & {c.name for c in catalog.tables[u].columns}:
            continue
        path = catalog.join_path(b, u, max_hops=2)
        if path and not catalog.fan_out(path):
            got = sorted(want & {c.name for c in catalog.tables[u].columns})
            return f". {', '.join(got)} is also in {u}, which IS linked to {b}: {catalog.join_sql(path)}"
    return ""


def join_hints(tables: list[str], catalog: Catalog, targets: list[str] | None = None, limit: int = 4,
               used: dict[str, set[str]] | None = None) -> list[str]:
    """How the query's tables (and any tables holding a missing column) really connect, from the foreign keys. A path that
    only goes through a shared parent (child -> parent <- child) is flagged, not recommended, with a real alternative."""
    out: list[str] = []
    pairs = [(a, b) for i, a in enumerate(tables) for b in tables[i + 1:]]
    pairs += [(tables[0], t) for t in (targets or []) if tables and t not in tables]
    for a, b in pairs:
        path = catalog.join_path(a, b)
        if path:
            shared = catalog.fan_out(path)
            if shared:
                sub = _substitute(a, b, catalog, used or {}) or _substitute(b, a, catalog, used or {})
                line = (f"{a} and {b} are NOT directly related: they only share {shared}, so joining them pairs every {a} row "
                        f"with every {b} row of the same {shared} (wrong results){sub or '. Use a table that holds both facts instead'}")
            else:
                line = catalog.join_sql(path)
            if line not in out:
                out.append(line)
        if len(out) >= limit:
            break
    return out


def column_hint(message: str, catalog: Catalog, sql_text: str = "") -> str:
    """Make a schema error actionable for a small model: which table lacks the column, where it actually is, and how the
    tables join along real foreign keys."""
    quoted = re.findall(r"['\"`]([A-Za-z_]\w*)['\"`]", message)
    names = {n.lower() for n in (quoted or re.findall(r"[A-Za-z_]\w*", message))}
    tables, alias = query_tables(sql_text, catalog) if sql_text else ([], {})
    where: dict[str, list[str]] = {}
    for t, tbl in catalog.tables.items():
        for c in tbl.columns:
            if c.name in names and t not in names:
                where.setdefault(c.name, []).append(t)
    out = ""
    used, missing = column_usage(sql_text, catalog, alias, names) if sql_text else ({}, {})
    lacking = [f"{t} has no column {c}" for t, cs in missing.items() for c in sorted(cs)]
    if lacking:
        out += "\nThe mistake: " + "; ".join(lacking) + "."
    # a table that has the wrongly expected columns AND what the query reads from the table it misused is the right one
    for t, miss in missing.items():
        need = miss | used.get(t, set())
        alts = [u for u, tbl in catalog.tables.items() if u != t and need <= {c.name for c in tbl.columns}]
        if alts:
            out += f"\nUse {' or '.join(alts)} instead of {t}: it has {', '.join(sorted(need))}."
    parts = [f"{col} exists in: {', '.join(ts)}" for col, ts in where.items()]
    if parts:
        out += "\nWhere those columns are: " + "; ".join(parts) + "."
    if tables:
        targets = [ts[0] for col, ts in where.items() if not any(t in ts for t in tables)]
        joins = join_hints(tables, catalog, targets, used=used)
        if joins:
            out += "\nThese tables connect through foreign keys like this (use these join conditions): " + " | ".join(joins)
    # a view is only worth suggesting when the query already uses it, or when it really has the missing columns
    views = [f"{catalog.schema}.{t} already has: {', '.join(c.name for c in tbl.columns)}" for t, tbl in catalog.tables.items()
             if tbl.kind == "view" and (t in tables or (names and names <= {c.name for c in tbl.columns}))]
    if views:
        out += "\nSimplest fix: query the view alone, no joins needed for these columns. " + " ".join(views)
    return out


def repeat_hint(sql_text: str, catalog: Catalog) -> str:
    """Instead of a bare refusal, show the model the real structure of the tables it keeps querying."""
    tables, _ = query_tables(sql_text, catalog)
    out = "This exact query already ran, and running it again gives the same result. Write a DIFFERENT query."
    if tables:
        out += f"\nThe tables you used, with their real columns and keys:\n{catalog.describe(only=tables)}"
        joins = join_hints(tables, catalog)
        if joins:
            out += "\nThey connect through foreign keys like this: " + " | ".join(joins)
    return out


class AnalystState(TypedDict, total=False):
    analysis_id: str
    question: str            # what the user typed
    standalone: str          # the question the agent answers (rewritten follow-up, or the same)
    context: list[dict[str, Any]]
    chart_request: str | None
    catalog_text: str
    steps: list[dict[str, Any]]
    attempts: list[dict[str, Any]]
    queries: int
    pending: dict[str, Any] | None
    candidate: dict[str, Any] | None      # a result that ran but raised warnings
    warned: list[str]
    checks: list[dict[str, Any]]
    diagnosis: dict[str, Any] | None
    sql_to_run: str | None
    draft: dict[str, Any]
    result: dict[str, Any] | None
    started: float
    outcome: str             # completed | needs_clarification | rejected_unsafe | failed
    error: str | None
    error_code: str | None
    kind: str
    absent: bool             # the diagnosis PROVED there is no matching data


@dataclass
class Deps:
    llm: LLMClient
    sql_llm: LLMClient
    executor: QueryExecutor
    catalog: Catalog
    max_rows: int = 500
    max_steps: int = 14
    max_queries: int = 6
    time_budget_s: float = 180.0
    data_facts: str = ""
    max_repairs: int = 2          # legacy (reported in /dataset)
    title: str = ""               # dataset title and agent notes (services/workspaces.py)
    notes: str = ""


def safe_error(e: Exception) -> str:
    return e.message if isinstance(e, AppError) else f"Unexpected {type(e).__name__}."


async def _usage(aid: str, res: LLMResult) -> None:
    async with session_scope() as s:
        a = await s.get(Analysis, aid)
        if a:
            a.prompt_tokens += res.usage.prompt_tokens
            a.completion_tokens += res.usage.completion_tokens
            a.model = res.model


def partial_json_string(text: str, field: str) -> str | None:
    """The (possibly unfinished) value of a string field in streaming JSON: '{"thought": "The cou' -> 'The cou'."""
    m = re.search(rf'"{re.escape(field)}"\s*:\s*"', text)
    if not m:
        return None
    out, i = [], m.end()
    esc = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "/": "/", "r": "", "b": "", "f": ""}
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            if i + 1 >= len(text):
                break
            nxt = text[i + 1]
            if nxt == "u":
                if i + 6 > len(text):
                    break
                try:
                    out.append(chr(int(text[i + 2:i + 6], 16)))
                except ValueError:
                    pass
                i += 6
                continue
            out.append(esc.get(nxt, nxt))
            i += 2
            continue
        if ch == '"':
            break
        out.append(ch)
        i += 1
    return "".join(out)


def streamer(aid: str, field: str, phase: str, step: int | None = None, every_s: float = 0.25) -> Callable[[str], Awaitable[None]]:
    """on_delta hook: persists the growing `field` text as `thought` events (throttled), which SSE streams to the UI."""
    last_t, last_sent = [0.0], [""]

    async def on_delta(text: str) -> None:
        value = partial_json_string(text, field)
        if not value or value == last_sent[0]:
            return
        now = time.monotonic()
        if now - last_t[0] < every_s:
            return
        last_t[0], last_sent[0] = now, value
        async with session_scope() as s:
            await events.add(s, aid, "thought", None, "streaming", phase=phase, step=step, text=value[:1500])
    return on_delta


def node(name: str):
    def deco(fn):
        @wraps(fn)
        async def wrapper(state: AnalystState) -> dict:
            aid = state["analysis_id"]
            async with session_scope() as s:
                a = await s.get(Analysis, aid)
                if a:
                    a.stage, a.status = name, "running"
                await events.add(s, aid, "node", name, "running", step=len(state.get("steps") or []) + 1 if name in ("plan", "act") else None)
            t0 = time.perf_counter()
            try:
                out = await fn(state) or {}
            except Exception as e:
                async with session_scope() as s:
                    await events.add(s, aid, "node", name, "failed", duration_ms=int((time.perf_counter() - t0) * 1000), error=safe_error(e))
                raise
            summary, status = out.pop("_summary", None), out.pop("_status", "completed")
            async with session_scope() as s:
                await events.add(s, aid, "node", name, status, duration_ms=int((time.perf_counter() - t0) * 1000), summary=summary)
            return out
        return wrapper
    return deco


def _result_dict(r) -> dict[str, Any]:
    return {"columns": r.columns, "types": r.types, "rows": r.rows, "row_count": r.row_count, "truncated": r.truncated,
            "duration_ms": r.duration_ms}


def build_graph(d: Deps) -> StateGraph:
    tools = DataTools(d.catalog, d.executor)
    diagnoser = Diagnoser(tools, max_rows=d.max_rows)

    async def persist_steps(state: AnalystState, steps: list[dict[str, Any]], attempts: list[dict[str, Any]] | None = None, **extra) -> None:
        async with session_scope() as s:
            a = await s.get(Analysis, state["analysis_id"])
            if a:
                a.steps = steps
                if attempts is not None:
                    a.attempts = attempts
                for k, v in extra.items():
                    setattr(a, k, v)

    @node("contextualize")
    async def contextualize(state: AnalystState) -> dict:
        ctx = state.get("context") or []
        base = {"steps": [], "attempts": [], "queries": 0, "warned": [], "checks": [], "started": time.monotonic(),
                "standalone": state["question"], "kind": "question"}
        refusal = unsafe_request(state["question"])
        if refusal:   # refused before any model call: the agent would otherwise "comply" with an unrelated harmless query
            return {**base, "outcome": "rejected_unsafe", "error": refusal, "error_code": "unsafe_request",
                    "_summary": "Refused: not a read-only question", "_status": "failed"}
        if not ctx:
            return {**base, "_summary": "New question"}
        want = revisualize_request(state["question"])
        if want and ctx[-1].get("columns"):
            return {**base, "chart_request": want, "kind": "revisualize", "_summary": f"Chart change: {want}"}
        res = await d.llm.complete_structured(prompts.follow_up_messages(state["question"], ctx), FollowUp, name="contextualize",
                                              on_delta=streamer(state["analysis_id"], "thought", "context"))
        await _usage(state["analysis_id"], res)
        f = res.output
        standalone = f.standalone_question.strip() if f.is_follow_up and len(f.standalone_question.strip()) >= 3 else state["question"]
        async with session_scope() as s:
            a = await s.get(Analysis, state["analysis_id"])
            if a:
                a.standalone_question, a.kind = standalone, "follow_up" if f.is_follow_up else "question"
            await events.add(s, state["analysis_id"], "thought", None, "done", phase="context", text=f.thought)
        return {**base, "standalone": standalone, "kind": "follow_up" if f.is_follow_up else "question",
                "context": ctx if f.is_follow_up else [],
                "_summary": f"Follow-up → “{standalone}”" if f.is_follow_up else "New question"}

    @node("revisualize")
    async def revisualize(state: AnalystState) -> dict:
        prev = state["context"][-1]
        chart = choose_chart(prev["columns"], prev["types"], prev["rows"], prev["question"], prefer=state.get("chart_request"))
        ok = "requested_unavailable" not in chart
        note = (f"Same data as the previous answer, now shown as a {chart['type'].replace('_', ' ')} chart."
                if ok else f"A {state.get('chart_request')} chart doesn't fit this data's shape; showing it as a {chart['type'].replace('_', ' ')}. "
                           f"Available: {', '.join(chart['alternatives'])}.")
        result = {"columns": prev["columns"], "types": prev["types"], "rows": prev["rows"], "row_count": len(prev["rows"]),
                  "truncated": prev.get("truncated", False), "duration_ms": 0, "chart": chart, "summary": note, "key_findings": [],
                  "summary_source": "computed"}
        return {"result": result, "sql_to_run": prev.get("sql"), "outcome": "completed", "draft": {"explanation": prev.get("explanation")},
                "_summary": chart["type"]}

    @node("inspect_schema")
    async def inspect_schema(state: AnalystState) -> dict:
        return {"catalog_text": d.catalog.describe(), "_summary": f"{len(d.catalog.tables)} tables/views in schema {d.catalog.schema}"}

    @node("plan")
    async def plan(state: AnalystState) -> dict:
        n = len(state["steps"]) + 1
        msgs = prompts.agent_messages(state["standalone"], state["catalog_text"], d.catalog.schema, d.data_facts, state["steps"],
                                      state.get("context"), title=d.title, notes=d.notes)
        res = await d.sql_llm.complete_structured(msgs, AgentStep, name="agent_step",
                                                  on_delta=streamer(state["analysis_id"], "thought", "plan", n))
        await _usage(state["analysis_id"], res)
        p = res.output.model_dump()
        async with session_scope() as s:
            await events.add(s, state["analysis_id"], "thought", None, "done", phase="plan", step=n, text=p["thought"], action=p["action"])
        return {"pending": p, "_summary": f"Step {n}: {p['action']}"}

    async def _run_query(state: AnalystState, p: dict[str, Any], step: dict[str, Any]) -> dict[str, Any]:
        """Validate -> execute -> check -> (diagnose). Returns state updates; fills step['observation']/['status']/['data']."""
        upd: dict[str, Any] = {}
        attempts = list(state["attempts"])
        sql_text = (p.get("sql") or "").strip()
        if not sql_text:
            step.update(observation="run_query needs the sql field.", status="failed")
            return upd
        if any(a.get("sql") == sql_text for a in attempts):
            # a repeat isn't a new attempt: it costs a step but not the query budget, and the model gets the real table
            # structure back instead of a bare refusal (small models otherwise resend the same query until the budget ends)
            step.update(observation=repeat_hint(sql_text, d.catalog), status="failed")
            return upd
        queries = state["queries"] + 1
        upd["queries"] = queries
        stage = "draft" if queries == 1 else f"repair {queries - 1}"
        attempt: dict[str, Any] = {"stage": stage, "sql": sql_text}
        attempts.append(attempt)
        upd["attempts"] = attempts
        upd["draft"] = {"assumptions": p.get("assumptions") or [], "explanation": p.get("explanation") or ""}
        if queries == 1:
            async with session_scope() as s:
                a = await s.get(Analysis, state["analysis_id"])
                if a:
                    a.original_sql = sql_text
        v = validate_sql(sql_text, d.catalog.column_map(), max_rows=d.max_rows, allowed_schema=d.catalog.schema)
        if not v.ok:
            issue = v.issues[0]
            attempt.update(rule=issue.rule, error=issue.message)
            if issue.rule in UNSAFE_RULES:
                step.update(observation=f"Blocked by the security policy: {issue.message}", status="blocked")
                upd.update(outcome="rejected_unsafe", error=None)
                return upd
            hint = column_hint(issue.message, d.catalog, sql_text) if issue.rule == "unknown_column" else ""
            if issue.rule == "parse_error" and "CTE" in issue.message:
                hint += ("\nA WITH clause is only a definition: after the last `name AS (...)` you must write the final "
                         "SELECT ... FROM name. Or drop the WITH and write one plain SELECT.")
            if issue.rule == "system_catalog":
                hint += ("\nThe full schema (tables, columns, their descriptions and original names) is listed above; "
                         "use describe_table instead.")
            step.update(observation=f"Rejected by the validator: {v.feedback()}{hint}", status="failed")
            return upd
        data: dict[str, Any] = {"sql": v.sql}
        step["data"] = data
        try:
            r = await d.executor.run(v.sql or sql_text)
        except QueryError as e:
            attempt.update(rule=e.code, error=e.message)
            step.update(observation=e.message, status="failed")
            return upd
        res = _result_dict(r)
        checks = check_result(v.sql or sql_text, r.columns, r.types, r.rows, state["standalone"])
        upd["checks"] = [c.__dict__ for c in checks]
        preview = json.dumps({"columns": r.columns, "first_rows": r.rows[:5], "row_count": r.row_count}, default=str)
        data.update(columns=r.columns, rows=r.rows[:5], row_count=r.row_count, duration_ms=r.duration_ms)
        blocking = [c for c in checks if c.severity == "blocking"]
        if blocking:
            diag = await diagnoser.diagnose(v.sql or sql_text, question=state["standalone"])
            dd = diag.as_dict()
            upd["diagnosis"] = dd
            data["diagnosis"] = dd
            attempt.update(rule=blocking[0].code, error=blocking[0].message)
            if diag.verdict == "confirmed_absent":
                step.update(observation=f"{blocking[0].message}\n{diag.text()}", status="confirmed_absent")
                upd.update(sql_to_run=v.sql, result=res, outcome="completed", absent=True)
                return upd
            step.update(observation=f"{blocking[0].message} The database was inspected:\n{diag.text()}", status="empty")
            return upd
        new_warnings = [c for c in checks if c.severity == "warning" and c.code not in state["warned"]]
        if new_warnings and queries < d.max_queries:
            upd["warned"] = [*state["warned"], *(c.code for c in new_warnings)]
            upd["candidate"] = {"sql": v.sql, "result": res, "draft": upd["draft"]}
            step.update(observation=f"Result {preview}\nWarnings: " + " ".join(f"{c.message} {c.hint}" for c in new_warnings)
                        + "\nFix the query, or accept_result if the warning doesn't apply.", status="warning")
            return upd
        step.update(observation=f"Result {preview}", status="ok")
        upd.update(sql_to_run=v.sql, result=res, outcome="completed")
        return upd

    async def _inspect(p: dict[str, Any]) -> Observation:
        a = p["action"]
        if a == "find_value":
            return await tools.find_value(p.get("value") or "", p.get("table") or None, p.get("column") or None)
        if a == "distinct_values":
            return await tools.distinct_values(p.get("table") or "", p.get("column") or "")
        if a == "column_profile":
            return await tools.column_profile(p.get("table") or "", p.get("column") or "")
        if a == "describe_table":
            return await tools.describe_table(p.get("table") or "")
        return await tools.sample_rows(p.get("table") or "", 5)

    @node("act")
    async def act(state: AnalystState) -> dict:
        p = state["pending"] or {}
        n = len(state["steps"]) + 1
        t0 = time.perf_counter()
        args = {k: p.get(k) for k in ("table", "column", "value", "sql", "message") if p.get(k)}
        step: dict[str, Any] = {"n": n, "thought": p.get("thought", ""), "action": p.get("action"), "args": args,
                                "observation": "", "status": "ok", "data": {}}
        upd: dict[str, Any] = {"pending": None}
        action = p.get("action")
        ran_query = any(s["action"] == "run_query" for s in state["steps"])
        if action == "run_query":
            upd.update(await _run_query(state, p, step))
        elif action in INSPECT_ACTIONS:
            try:
                obs = await _inspect(p)
                step.update(observation=obs.text, data=obs.data, status="ok" if obs.found is not False else "not_found")
                val = (p.get("value") or "").strip().lower()
                holders = [t for t, tbl in d.catalog.tables.items() if any(c.name == val for c in tbl.columns)]
                if action == "find_value" and holders:   # it searched the data for a column name
                    step["observation"] += (f"\nNote: '{val}' is a COLUMN name, not a value. It is a column of: {', '.join(holders)}. "
                                            "Use describe_table to see a table's columns.")
            except (ToolError, QueryError) as e:
                step.update(observation=f"Error: {e.message}", status="failed")
        elif action == "accept_result":
            cand = state.get("candidate")
            strict = [c for c in state.get("checks") or [] if c.get("code") in STRICT_WARNINGS]
            if cand and strict and not any(s["action"] == "accept_result" for s in state["steps"]):
                # these warnings mean the numbers are very likely wrong for a normal business question: one refusal first
                step.update(observation=f"Not accepted yet: {strict[0]['message']} {strict[0]['hint']} Rewrite the query. "
                                        "Only accept again if the question explicitly asks for cancellations, postage or raw lines.",
                            status="failed")
            elif cand:
                step.update(observation=f"Accepted the previous result: {p.get('message') or 'warning does not apply'}", status="ok")
                upd.update(sql_to_run=cand["sql"], result=cand["result"], draft=cand["draft"], outcome="completed")
            else:
                step.update(observation="There is no result to accept yet. Run a query.", status="failed")
        elif action == "clarify":
            if ran_query:
                step.update(observation="Don't stop now: you already have database evidence. Keep investigating and query again.",
                            status="failed")
            else:
                step.update(observation=p.get("message") or "Needs clarification.", status="clarify")
                upd.update(outcome="needs_clarification", draft={"clarification": p.get("message") or ""})
        else:
            step.update(observation=f"Unknown action {action}.", status="failed")
        step["duration_ms"] = int((time.perf_counter() - t0) * 1000)
        steps = [*state["steps"], step]
        upd["steps"] = steps
        await persist_steps(state, steps, upd.get("attempts"), checks=upd.get("checks", state.get("checks") or []),
                            investigation=upd.get("diagnosis", state.get("diagnosis")))
        async with session_scope() as s:
            await events.add(s, state["analysis_id"], "step", None, step["status"], step=step)
        return {**upd, "_summary": f"{action}: {step['status']}", "_status": "failed" if step["status"] in ("failed", "blocked") else "completed"}

    @node("explain_results")
    async def explain_results(state: AnalystState) -> dict:
        r = state["result"] or {}
        diag = state.get("diagnosis") or {}
        confirmed = bool(state.get("absent")) and diag.get("verdict") == "confirmed_absent"
        chart = choose_chart(r["columns"], r["types"], r["rows"], state["standalone"])
        if confirmed:
            evidence = [p["note"].replace("absent: ", "") for p in diag.get("probes", []) if p.get("note")] or \
                       [f"{p['label']}: {p['count']} rows" for p in diag.get("probes", [])[:4]]
            summary = f"There is no matching data. {diag.get('summary', '')}".strip()
            table_only = {"type": "table", "alternatives": ["table"]}
            return {"result": {**r, "chart": table_only, "summary": summary, "key_findings": evidence[:4], "summary_source": "computed"},
                    "outcome": "completed", "_summary": "No data (proven)"}
        facts = compute_facts(r["columns"], r["types"], r["rows"])
        res = await d.llm.complete_structured(prompts.summary_messages(state["standalone"], state.get("sql_to_run") or "", r["columns"],
                                                                       r["rows"], r["truncated"], facts_text(facts)),
                                              ResultSummary, name="explain_results",
                                              on_delta=streamer(state["analysis_id"], "summary", "explain"))
        await _usage(state["analysis_id"], res)
        summary, findings, source = res.output.summary, res.output.key_findings, "model"
        if not summary_is_grounded(" ".join([summary, *findings]), r["rows"], facts):
            summary, findings, source = fallback_summary(state["standalone"], facts), [], "computed"
        return {"result": {**r, "chart": chart, "summary": summary, "key_findings": findings, "summary_source": source},
                "outcome": "completed", "_summary": f"Chart: {chart['type']}; summary {source}"}

    async def give_up(state: AnalystState) -> dict:
        cand = state.get("candidate")
        if cand:   # out of budget but a (warned) result exists: show it, warnings stay attached
            return {"sql_to_run": cand["sql"], "result": cand["result"], "draft": cand["draft"], "outcome": "completed"}
        diag = state.get("diagnosis") or {}
        why = ("the step budget" if len(state["steps"]) >= d.max_steps
               else "the query budget" if state["queries"] >= d.max_queries else "the time budget")
        msg = f"Stopped after {len(state['steps'])} steps ({why} was reached) without a confirmed answer."
        if diag:
            msg += f" Last diagnosis: {diag.get('summary', '')}"
        return {"outcome": "failed", "error": msg}

    def route_context(s: AnalystState) -> str:
        if s.get("outcome"):
            return END
        return "revisualize" if s.get("kind") == "revisualize" else "inspect_schema"

    def route_act(s: AnalystState) -> str:
        if s.get("outcome") == "completed" and s.get("result") is not None:
            return "explain_results"
        if s.get("outcome"):
            return END
        over = (len(s["steps"]) >= d.max_steps or s["queries"] >= d.max_queries
                or time.monotonic() - s["started"] > d.time_budget_s)
        return "give_up" if over else "plan"

    g = StateGraph(AnalystState)
    for name, fn in [("contextualize", contextualize), ("revisualize", revisualize), ("inspect_schema", inspect_schema), ("plan", plan),
                     ("act", act), ("explain_results", explain_results), ("give_up", give_up)]:
        g.add_node(name, fn)
    g.add_edge(START, "contextualize")
    g.add_conditional_edges("contextualize", route_context, {"revisualize": "revisualize", "inspect_schema": "inspect_schema", END: END})
    g.add_edge("revisualize", END)
    g.add_edge("inspect_schema", "plan")
    g.add_edge("plan", "act")
    g.add_conditional_edges("act", route_act, {"explain_results": "explain_results", "plan": "plan", "give_up": "give_up", END: END})
    g.add_edge("explain_results", END)
    g.add_edge("give_up", END)
    return g
