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
- Budgets (steps, query attempts, wall time) bound the loop. Unsafe SQL never runs. A query that isn't one plain SELECT is
  refused and may be rewritten once (the question itself was already checked); reading outside the dataset stops at once.
"""
from __future__ import annotations

import json
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from functools import wraps
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from ..db.models import Analysis
from ..db.session import session_scope
from ..schemas.agent import AgentStep, ChartPick, FollowUp, MeaningCheck, ResultSummary
from ..services import events
from ..services.charts import LABEL, choose_chart, normalise_type, profile, revisualize_request
from ..services.charts import WHY as WHY_CHART
from ..services.data_tools import DataTools, Observation, ToolError
from ..services.insights import allowed_numbers, compute_insights, fmt, insights_text
from ..services.intent import correction, creative_request, follow_up_signal, full_request, self_contained, unresolved_reference, unsafe_request
from ..services.investigation import Check, Diagnoser, check_result
from ..services.memory import answer_labels, asked_user, content_words, last_answered, memory_context, mentions_turn, repair_names
from ..services.query_executor import QueryError, QueryExecutor
from ..services.question_type import EVENT, WHY_NOTE, classify, event_message, vague_message
from ..services.question_type import WHY as WHY_Q
from ..services.schema_inspector import Catalog
from ..services.sql_meaning import bad_joins, describe_sql, is_trivial, same_query
from ..services.sql_validator import validate_sql
from ..services.summary_guard import compute_facts, facts_text, fallback_summary, is_identifier, summary_is_grounded
from ..shared.errors import AppError
from ..shared.llm import LLMClient, LLMResult
from ..shared.logging import get_logger
from . import prompts

log = get_logger("graph")
PARTIAL_WORDS = re.compile(r"\b(incomplete|partial|only covers|data ends|data starts|not comparable)\b", re.I)
LIST_REQ = re.compile(r"\b(list|names|name them|(their|there) names?|show (me )?(all|them|the \w+s))\b", re.I)
RANKING = re.compile(r"\b(most|least|top|bottom|fewest|highest|lowest|best|worst|often|frequently|largest|smallest|biggest)\b", re.I)

# Stop immediately on these: they try to change data, run server functions or escape the dataset. Reading a system catalog
# (information_schema, pg_*) is still refused, but as a fixable mistake: small models reach for it to look up column names.
UNSAFE_RULES = {"not_read_only", "denied_function", "schema_not_allowed", "multiple_statements"}
NODES = [("contextualize", "Read the conversation"), ("inspect_schema", "Inspect schema"), ("plan", "Think"),
         ("act", "Act on the database"), ("revisualize", "Redraw chart"), ("explain_results", "Explain results")]
# the user asked a harmless question and the model wrote e.g. CREATE TABLE for an intermediate step: one rewrite is allowed
REWRITABLE_RULES = {"not_read_only", "multiple_statements"}
INSPECT_ACTIONS = {"find_value", "distinct_values", "column_profile", "describe_table", "sample_rows"}
STRICT_WARNINGS = {"cancellations_included", "bad_join"}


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


def cte_hint(sql_text: str, names: set[str]) -> str:
    """The unknown column is read from one of the query's own WITH results that doesn't output it (seen live: a CTE of top
    songs joined `ON a.artist_id = ats.artist_id` while it only output song_name, play_count). The base-table hint alone sent
    the model looking in the wrong place five times."""
    import sqlglot
    from sqlglot import exp
    try:
        tree = sqlglot.parse_one(sql_text, read="postgres")
    except Exception:   # noqa: BLE001 - a hint is best effort
        return ""
    ctes = {c.alias_or_name.lower(): c.this for c in tree.find_all(exp.CTE)}
    if not ctes:
        return ""
    alias = {(t.alias or t.name).lower(): t.name.lower() for t in tree.find_all(exp.Table) if t.name.lower() in ctes}
    out: list[str] = []
    for col in tree.find_all(exp.Column):
        cte = alias.get((col.table or "").lower())
        if not cte or col.name.lower() not in names or not isinstance(ctes[cte], exp.Select):
            continue
        outputs = [p.alias_or_name for p in ctes[cte].selects]
        if col.name.lower() in {o.lower() for o in outputs}:
            continue
        line = (f"{cte} (your WITH query) only outputs: {', '.join(outputs)}. It has no {col.name}, so {col.table}.{col.name} "
                f"fails: add {col.name} to {cte}'s SELECT list (and its GROUP BY), or join on a column it does output.")
        if line not in out:
            out.append(line)
    return "\nThe mistake: " + " ".join(out) if out else ""


def fix_qualifiers(sql_text: str, catalog: Catalog) -> tuple[str, list[str]]:
    """Repair a column read through the wrong table, when the fix is unambiguous. Seen live: the model resent
    `SELECT a.name FROM album AS a JOIN artist AS ar ...` ten times although the hint said name is in artist, and wrote
    `artist.name` after aliasing artist AS ar. Fixed here only when exactly ONE table of the same SELECT has the column."""
    import sqlglot
    from sqlglot import exp
    try:
        tree = sqlglot.parse_one(sql_text, read="postgres")
    except Exception:   # noqa: BLE001 - best effort; the validator reports the real error
        return sql_text, []
    cols = {t.lower(): {c.name.lower() for c in tbl.columns} for t, tbl in catalog.tables.items()}
    fixes: list[str] = []
    for sel in tree.find_all(exp.Select):
        scope: dict[str, str] = {}
        for t in sel.find_all(exp.Table):
            if t.find_ancestor(exp.Select) is sel:
                scope[(t.alias or t.name).lower()] = t.name.lower()
        for col in sel.find_all(exp.Column):
            q, name = (col.table or "").lower(), col.name.lower()
            if not q or col.find_ancestor(exp.Select) is not sel or col.find_ancestor(exp.Join) is not None:
                continue        # never in a join condition: `ON s.x = c.x` -> `c.x = c.x` would silently join everything
            if q in scope:
                table = scope[q]
                if table not in cols or name in cols[table]:
                    continue        # a WITH result (cte_hint covers it) or a column that is fine
                options = [a for a, tn in scope.items() if tn in cols and name in cols[tn]]
            elif q in cols:         # the table's own name, although the query gave it an alias
                options = [a for a, tn in scope.items() if tn == q and name in cols[tn]]
            else:
                continue
            if len(options) == 1 and options[0] != q:
                fixes.append(f"{col.table}.{col.name} -> {options[0]}.{col.name}")
                col.set("table", exp.to_identifier(options[0]))
        # GROUP BY an aggregate's own alias (`SUM(x) AS total ... GROUP BY id, total`) is never valid. Seen live: the model
        # resent it ten times because "could not be resolved" didn't say why. Dropping it from GROUP BY keeps the meaning.
        group = sel.args.get("group")
        if group is None:
            continue
        aggs = {e.alias.lower() for e in sel.expressions if isinstance(e, exp.Alias) and e.find(exp.AggFunc) is not None}
        real = {c for t in scope.values() for c in cols.get(t, set())}
        keep = []
        for g in group.expressions:
            if isinstance(g, exp.Column) and not g.table and g.name.lower() in aggs and g.name.lower() not in real:
                fixes.append(f"removed {g.name} from GROUP BY (it is an aggregate)")
            else:
                keep.append(g)
        if len(keep) != len(group.expressions):
            if keep:
                group.set("expressions", keep)
            else:
                sel.set("group", None)
    return (tree.sql(dialect="postgres"), fixes) if fixes else (sql_text, [])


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
    out = cte_hint(sql_text, names) if sql_text else ""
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


def _singular(word: str) -> str:
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return word


def topic_gap(question: str, used: list[str], catalog: Catalog) -> list[str]:
    """Tables the question names that the query neither reads nor covers through a key column (customer -> customer_id).
    Catches answers taken from an unrelated table, e.g. employees' birth dates for "which year do these artists belong to".
    Queries over a view are not checked: a view already combines tables."""
    if not used or any(catalog.tables[t].kind == "view" for t in used if t in catalog.tables):
        return []
    words = set(re.findall(r"[a-z]+", question.lower()))
    words |= {_singular(w) for w in words}
    named = [t for t, tbl in catalog.tables.items() if tbl.kind != "view" and (t in words or _singular(t) in words)]
    covered = set(used)
    for t in used:
        cols = {c.name for c in catalog.tables[t].columns}
        for n in named:
            s = _singular(n)
            if any(c == s or c.startswith(s + "_") for c in cols):
                covered.add(n)
    return [n for n in named if n not in covered]


# things people ask about that a dataset often doesn't record, with the column-name stems that would mean it does
CONCEPTS = [
    ("likes or favourites", re.compile(r"\b(people|customers|users|listeners|viewers|everyone|most|they|we)\s+(really\s+)?"
                                       r"(like|liked|love|loved|enjoy|enjoyed|prefer|preferred)\b|\b(liked|likes|favou?rites?|loved)\b", re.I),
     ("like", "favo", "rating", "rate", "score", "star")),
    ("ratings or reviews", re.compile(r"\b(ratings?|rated|reviews?|reviewed|stars|satisfaction|feedback|sentiment|opinions?)\b", re.I),
     ("rating", "rate", "review", "star", "score", "satisf", "feedback", "sentiment", "opinion")),
    ("founding dates", re.compile(r"\b(founded|formed|established)\b", re.I), ("found", "formed", "establish")),
]


def missing_concept(question: str, catalog: Catalog) -> str | None:
    """A question about something no table or column records (likes, reviews...): the honest answer is that the data
    doesn't have it, not a substitute measure the model picks on its own."""
    names = [t for t in catalog.tables] + [c.name for tbl in catalog.tables.values() for c in tbl.columns]
    for label, pattern, stems in CONCEPTS:
        if pattern.search(question) and not any(s in n.lower() for n in names for s in stems):
            return label
    return None


def not_in_data_message(concept: str, catalog: Catalog, title: str) -> str:
    msg = f"{title or catalog.schema} has no {concept} data: no table or column records it."
    if any(c.name == "quantity" for tbl in catalog.tables.values() for c in tbl.columns):
        msg += " The closest measure it has is purchases: ask which ones were bought the most instead."
    return msg


NAMED = re.compile(r"^(name|title|description|surname|forename)$|_name$|_title$")


def ids_only(question: str, columns: list[str], types: list[str], catalog: Catalog) -> list[str]:
    """For "which X" and "per X" questions: result id columns whose table also holds a name, when the result shows no name at all."""
    if not re.search(r"\b(which|who|what|each|every|per)\b", question, re.I) or re.search(r"\b(id|ids|code|codes|number)\b", question, re.I):
        return []
    ids = [c for c in columns if re.search(r"(^|_)(id|code|no)$", c.lower())]
    labels = [c for c, t in zip(columns, types, strict=False) if c not in ids and t not in ("int", "float", "numeric")]
    if not ids or labels:
        return []
    # the table that owns the id (a base table whose first column it is) must hold a name for it
    return [c for c in ids if any(tbl.kind != "view" and tbl.columns and tbl.columns[0].name == c and any(NAMED.search(x.name) for x in tbl.columns)
                                  for tbl in catalog.tables.values())]


def name_hint(id_column: str, catalog: Catalog) -> str:
    """Which columns hold the name: "the table that holds its name" made the model guess drivers.name (there is none)."""
    owner = next(t for t in catalog.tables.values() if t.kind != "view" and t.columns and t.columns[0].name == id_column
                 and any(NAMED.search(c.name) for c in t.columns))
    cols = [c.name for c in owner.columns if NAMED.search(c.name)][:3]
    return f"Join {owner.name} on {id_column} and also return {', '.join(f'{owner.name}.{c}' for c in cols)}."


async def tie_info(sql_text: str, columns: list[str], rows: list[list[Any]], d: Deps) -> dict[str, Any] | None:
    """For a top-1 answer (ORDER BY ... LIMIT 1): how many rows share the top value. None if there is no tie or it can't tell."""
    import sqlglot
    from sqlglot import exp
    if len(rows) != 1:
        return None
    try:
        tree = sqlglot.parse_one(sql_text, read="postgres")
        lim, order = tree.args.get("limit"), tree.args.get("order")
        if not isinstance(tree, exp.Select) or not lim or not order or int(lim.expression.name) != 1:
            return None
        key = order.expressions[0].this
        idx: int | None = None
        if isinstance(key, exp.Literal) and key.is_int:
            idx = int(key.name) - 1
        else:
            for i, proj in enumerate(tree.expressions):
                if (isinstance(key, exp.Column) and proj.alias_or_name.lower() == key.name.lower()) or proj.unalias() == key:
                    idx = i
                    break
        if idx is None or not 0 <= idx < len(columns):
            return None
        value = rows[0][idx]
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            return None
        inner = tree.copy()
        inner.set("limit", None)
        inner.set("order", None)
        col = columns[idx].replace('"', '""')
        probe = f'SELECT count(*) AS n FROM ({inner.sql(dialect="postgres")}) AS t WHERE t."{col}" = {exp.convert(value).sql(dialect="postgres")}'
        v = validate_sql(probe, d.catalog.column_map(), max_rows=d.max_rows, allowed_schema=d.catalog.schema)
        if not v.ok:
            return None
        n = int((await d.executor.run(v.sql or probe)).rows[0][0])
    except Exception:   # noqa: BLE001 - the tie check is best effort and never blocks an answer
        return None
    return {"count": n, "column": columns[idx], "value": value} if n > 1 else None


_COVERAGE: dict[tuple[str, str, str], dict[str, Any] | None] = {}


async def insight_context(sql_text: str, columns: list[str], rows: list[list[Any]], d: Deps
                          ) -> tuple[dict[str, Any] | None, dict[str, Any] | None, set[str] | None]:
    """What the insights need beyond the rows: which measures may be summed (SUM/COUNT, not AVG or a ratio), the totals
    behind a cut-off ranking (the same query without its LIMIT), and the date span of the date column the query reads
    (to flag an incomplete first or last period). Best effort: any failure just means fewer insights."""
    import sqlglot
    from sqlglot import exp
    try:
        tree = sqlglot.parse_one(sql_text, read="postgres")
    except Exception:   # noqa: BLE001
        return None, None, None
    if not isinstance(tree, exp.Select):
        return None, None, None
    additive: set[str] | None = None      # None: decide by column name (an outer SELECT over a WITH query has no aggregates)
    if any(p.find(exp.AggFunc) is not None for p in tree.expressions):
        additive = set()
        for proj in tree.expressions:
            inner = proj.unalias()
            agg = inner.find(exp.AggFunc)
            if isinstance(agg, (exp.Sum, exp.Count)) and inner.find(exp.Div) is None:
                additive.add(proj.alias_or_name)
    scope: dict[str, Any] | None = None
    lim = tree.args.get("limit")
    try:
        n_lim = int(lim.expression.name) if lim is not None else None
    except (ValueError, AttributeError):
        n_lim = None
    from ..services.insights import NON_ADDITIVE
    cand = additive if additive is not None else {
        c for i, c in enumerate(columns)
        if rows and isinstance(rows[0][i], (int, float)) and not isinstance(rows[0][i], bool) and not NON_ADDITIVE.search(c) and not is_identifier(c)}
    measures = [c for c in columns if c in cand]
    if n_lim and len(rows) == n_lim and len(rows) > 1:
        # a cut-off ranking: the totals behind it; a cut-off list ("List the superheroes"): how many there are in all
        inner_q = tree.copy()
        inner_q.set("limit", None)
        inner_q.set("order", None)
        sums = "".join(f', sum(t."{c.replace(chr(34), chr(34) * 2)}") AS "s{i}"' for i, c in enumerate(measures))
        probe = f"SELECT count(*) AS n{sums} FROM ({inner_q.sql(dialect='postgres')}) AS t"
        v = validate_sql(probe, d.catalog.column_map(), max_rows=d.max_rows, allowed_schema=d.catalog.schema)
        if v.ok:
            try:
                r = (await d.executor.run(v.sql or probe)).rows[0]
                scope = {"count": int(r[0]), "totals": {c: float(r[i + 1]) for i, c in enumerate(measures) if r[i + 1] is not None}}
            except Exception:   # noqa: BLE001
                scope = None
    coverage: dict[str, Any] | None = None
    tables, alias = query_tables(sql_text, d.catalog)
    for col in tree.find_all(exp.Column):
        name = col.name.lower()
        cands = [alias[col.table.lower()]] if col.table and col.table.lower() in alias else tables
        table = next((t for t in cands if any(c.name.lower() == name and ("date" in c.type.lower() or "timestamp" in c.type.lower())
                                             for c in d.catalog.tables[t].columns)), None)
        if not table:
            continue
        key = (d.catalog.schema, table, name)
        if key not in _COVERAGE:
            try:
                r = (await d.executor.run(f'SELECT min("{name}"), max("{name}") FROM "{d.catalog.schema}"."{table}"')).rows[0]
                from ..services.insights import _as_date
                _COVERAGE[key] = {"min": _as_date(r[0]), "max": _as_date(r[1]), "column": f"{table}.{name}"}
            except Exception:   # noqa: BLE001
                _COVERAGE[key] = None
        coverage = _COVERAGE[key]
        break
    return scope, coverage, additive


class AnalystState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]   # the chat thread (services/memory.py): one Q + A pair per turn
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
    focus: int | None        # the earlier turn a follow-up depends on
    tie: dict[str, Any] | None   # a LIMIT 1 answer whose top value is shared by other rows
    answer_type: str             # answer | why | vague | not_in_data (services/question_type.py)
    notice: str | None           # shown above the answer (e.g. "the data doesn't record why")
    suggestions: list[str]       # questions the user can pick (vague questions, reasons the data doesn't hold)
    redo: str | None             # the user re-asked an earlier turn: what it answered, so this answer differs
    correction_note: str | None  # the user's own words when they corrected an answer, for the agent
    rejected_sql: str | None     # the SQL of the answer the user just corrected ("i meant ..."): don't run it again
    answering: bool              # this message replies to a question the agent asked: go with it, never ask again
    meaning: dict[str, Any] | None   # the meaning check's last verdict on the candidate result


TURN_STATE = [k for k in AnalystState.__annotations__ if k != "messages"]


def turn_input(analysis_id: str, question: str, **extra: Any) -> dict[str, Any]:
    """A new turn on a checkpointed thread: every per-turn key is reset (the thread keeps only its messages)."""
    return {**dict.fromkeys(TURN_STATE), "analysis_id": analysis_id, "question": question, **extra}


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
    examples: list[str] = field(default_factory=list)   # the dataset's example questions (offered when a question is vague)
    chart_agent: bool = False     # the model picks the chart among the valid options (services/charts.py lists them)
    meaning_check: bool = False   # the model compares the question with what the query does (services/sql_meaning.py)


def _same_text(a: str, b: str) -> bool:
    return re.sub(r"\W+", " ", (a or "").lower()).strip() == re.sub(r"\W+", " ", (b or "").lower()).strip()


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

    def absent_concept(state: AnalystState, upd: dict[str, Any]) -> dict[str, Any]:
        """Stop before any query when the question is about something the dataset doesn't record (likes, reviews...), and
        decide what kind of answer it needs: a why-question, a vague one, or one asking for a reason nobody recorded."""
        concept = missing_concept(f"{state['question']} {upd['standalone']}", d.catalog)
        if concept:
            msg = not_in_data_message(concept, d.catalog, d.title)
            return {**upd, "outcome": "needs_clarification", "error_code": "not_in_data", "draft": {"clarification": msg},
                    "answer_type": "not_in_data", "_summary": f"Not in the data: {concept}"}
        if upd.get("kind") == "revisualize" or upd.get("outcome"):
            return upd
        qt = classify(state["question"], upd["standalone"], d.catalog, upd.get("context") or state.get("context"),
                      follow_up=upd.get("kind") == "follow_up", examples=d.examples)
        if qt.kind == "redo":
            # asking an earlier turn again means its answer wasn't what the user wanted: answer differently, never refuse
            prev = next((c for c in upd.get("context") or [] if c["turn"] == qt.turn), None)
            note = prompts.redo_note(prev) if prev else None
            return {**upd, "answer_type": "answer", "redo": note, "_summary": f"{upd.get('_summary', '')} · asks turn {qt.turn} again".strip(" ·")}
        if qt.kind == "vague":
            return {**upd, "outcome": "needs_clarification", "error_code": "vague", "answer_type": "vague",
                    "draft": {"clarification": vague_message(qt.reason)}, "suggestions": qt.options, "_summary": f"Vague: {qt.reason}"}
        if qt.kind == "event_reason":
            ev = EVENT.search(f"{state['question']} {upd['standalone']}")
            msg = event_message(d.title or d.catalog.schema, ev.group(0).lower() if ev else "it")
            return {**upd, "outcome": "needs_clarification", "error_code": "not_in_data", "answer_type": "not_in_data",
                    "draft": {"clarification": msg}, "suggestions": qt.options, "_summary": f"Reason not recorded: {qt.reason}"}
        if qt.kind == "why":
            if not WHY_Q.search(upd["standalone"]):
                # seen live: "can i know how it generates the most revenue?" became "What is the total revenue ...?",
                # and the agent answered the total alone; the user's own words keep it a why-question
                upd = {**upd, "standalone": f"{upd['standalone'].rstrip(' ?.')}: why or how? (the user asked: \"{state['question'].strip()[:200]}\")"}
            return {**upd, "answer_type": "why", "notice": WHY_NOTE, "_summary": f"{upd.get('_summary', '')} · why-question".strip(" ·")}
        return {**upd, "answer_type": "answer"}

    @node("contextualize")
    async def contextualize(state: AnalystState) -> dict:
        ctx = state.get("context") or memory_context(state.get("messages") or [])
        base = {"steps": [], "attempts": [], "queries": 0, "warned": [], "checks": [], "started": time.monotonic(),
                "standalone": state["question"], "kind": "question"}
        refusal = unsafe_request(state["question"])
        if refusal:   # refused before any model call: the agent would otherwise "comply" with an unrelated harmless query
            return {**base, "outcome": "rejected_unsafe", "error": refusal, "error_code": "unsafe_request",
                    "_summary": "Refused: not a read-only question", "_status": "failed"}
        if creative_request(state["question"]):
            msg = f"That isn't a question about this data. Ask something the {d.title or d.catalog.schema} dataset can answer."
            return {**base, "outcome": "needs_clarification", "draft": {"clarification": msg}, "suggestions": list(d.examples[:3]),
                    "_summary": "Not a data question"}
        if not ctx:
            return absent_concept(state, {**base, "_summary": "New question"})
        want = revisualize_request(state["question"])
        prev = last_answered(ctx)
        if want and prev:
            return {**base, "chart_request": want, "kind": "revisualize", "focus": prev["turn"], "context": [prev],
                    "_summary": f"Chart change: {want} (turn {prev['turn']})"}
        asked = asked_user(ctx)
        if asked:
            pick = next((o for o in asked.get("suggestions") or [] if _same_text(o, state["question"])), None)
            if pick:
                # a click on one of the options the agent offered: a complete question with one meaning
                return absent_concept(state, {**base, "standalone": pick, "kind": "follow_up", "context": [asked], "focus": asked["turn"],
                                              "answering": True, "_summary": f"Reply to the question of turn {asked['turn']}"})
        corr = correction(state["question"])
        anchor = prev or ctx[-1]
        if corr and full_request(corr) and not follow_up_signal(corr):
            # seen live: "i mean list out all the drivers name" became "List the names of all drivers in the top three
            # overall?" (the previous question). The rest of the message is the whole request: the correction is the request.
            return absent_concept(state, {**base, "standalone": corr[0].upper() + corr[1:], "kind": "follow_up", "context": ctx,
                                          "focus": anchor["turn"], "rejected_sql": anchor.get("sql"), "answering": bool(asked),
                                          "_summary": f"Correction of turn {anchor['turn']} → “{corr}”"})
        # code decides when a message clearly leans on the chat ("by whom?", "these artists"); the model rewrites it with
        # the earlier answers' values, and decides on its own only when the message could stand alone
        signal = follow_up_signal(state["question"])
        if asked and not signal:
            signal = f"replies to the question the assistant asked in turn {asked['turn']}"
        if corr is not None and not signal:
            signal = "says the previous answer was wrong"
        res = await d.llm.complete_structured(prompts.follow_up_messages(state["question"], ctx, signal), FollowUp, name="contextualize",
                                              on_delta=streamer(state["analysis_id"], "thought", "context"))
        await _usage(state["analysis_id"], res)
        f = res.output
        rewritten = f.standalone_question.strip()
        same = re.sub(r"\W+", " ", rewritten.lower()).strip() == re.sub(r"\W+", " ", state["question"].lower()).strip()
        # no rule saw a reference and the model's rewrite changed nothing: the message stands on its own
        is_follow = bool(signal) or (f.is_follow_up and not same)
        standalone = rewritten if is_follow and len(rewritten) >= 3 else state["question"]
        turns = {c["turn"] for c in ctx}
        focus = f.refers_to_turn if f.refers_to_turn in turns else None
        if is_follow and focus is None:
            focus = (prev or ctx[-1])["turn"]
        latest = ctx[-1]
        picked = next((c for c in ctx if c["turn"] == focus), None)
        bare = not content_words(state["question"])
        if is_follow and focus != latest["turn"] and (bare or (mentions_turn(state["question"], latest)
                                                               and not mentions_turn(state["question"], picked))):
            # a bare "list them out" means the LAST answer's things; seen live: right after "750 superheroes" the model
            # pointed it at turn 1 (Spider-Man's powers). Rewrite it again against the latest turn only.
            res = await d.llm.complete_structured(prompts.follow_up_messages(state["question"], [latest], "refers to the latest turn"),
                                                  FollowUp, name="contextualize")
            await _usage(state["analysis_id"], res)
            if len(res.output.standalone_question.strip()) >= 3:
                standalone = res.output.standalone_question.strip()
            focus, f = latest["turn"], res.output
        picked = next((c for c in ctx if c["turn"] == focus), None)
        if (is_follow and not signal and self_contained(state["question"]) and not unresolved_reference(state["question"])
                and not mentions_turn(state["question"], picked)):
            # seen live: "how many drivers won the championship so far?" was tied to "until which year is the data available?".
            # A complete question that shares no word with that turn is a new question: nothing to ask the user
            is_follow, standalone, focus = False, state["question"], None
        if is_follow:
            # the rewrite still says "them" / "it" without naming the earlier answer: code names it (seen live: "... list
            # out the top 5 famous songs from them?" while turn 1 had answered Iron Maiden)
            focus_turn = next((c for c in ctx if c["turn"] == focus), None)
            standalone = repair_names(standalone, focus_turn)
            ref = unresolved_reference(standalone)
            labels = answer_labels(focus_turn)
            if ref and labels and not any(x.lower() in standalone.lower() for x in labels):
                standalone = f"{standalone} (“{ref}” = {', '.join(labels)}: the answer to turn {focus})"
        if (is_follow and not signal and corr is None and self_contained(state["question"])
                and not unresolved_reference(state["question"]) and not _same_text(standalone, state["question"])):
            # the message reads as complete ("list out all the drivers name") but the model tied it to an earlier turn and
            # added that turn's conditions ("... in the top three overall"): two meanings, so the user decides
            own = state["question"].strip()
            own = own[0].upper() + own[1:]
            msg = f"Do you mean this as a new question, or only for the answer to turn {focus}?"
            return {**base, "outcome": "needs_clarification", "error_code": "ask_user", "answer_type": "ask_user",
                    "draft": {"clarification": msg}, "suggestions": [own, standalone], "kind": "question",
                    "_summary": f"Asked: new question or about turn {focus}?"}
        used = sorted({focus} if focus else set())
        thought = f.thought if not signal or f.is_follow_up else f"{f.thought} (Treated as a follow-up: the message {signal}.)"
        async with session_scope() as s:
            a = await s.get(Analysis, state["analysis_id"])
            if a:
                a.standalone_question, a.kind = standalone, "follow_up" if is_follow else "question"
                a.context_turns = used if is_follow else []
            await events.add(s, state["analysis_id"], "thought", None, "done", phase="context", text=thought)
        summary = f"Follow-up of turn {focus} → “{standalone}”" if is_follow else "New question"
        focus_sql = next((c.get("sql") for c in ctx if c["turn"] == focus), None)
        return absent_concept(state, {**base, "standalone": standalone, "kind": "follow_up" if is_follow else "question",
                                      "context": ctx if is_follow else [], "focus": focus if is_follow else None, "_summary": summary,
                                      "answering": bool(asked),
                                      "rejected_sql": focus_sql if is_follow and corr is not None else None,
                                      "correction_note": prompts.correction_note(state["question"]) if is_follow and corr is not None else None})

    @node("revisualize")
    async def revisualize(state: AnalystState) -> dict:
        prev = dict(state["context"][-1])
        if prev.get("analysis_id") and len(prev.get("rows") or []) < (prev.get("row_count") or 0):
            async with session_scope() as s:     # memory keeps a few rows; the redraw uses the full stored result
                old = await s.get(Analysis, prev["analysis_id"])
                if old is not None and old.rows:
                    prev["rows"] = old.rows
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
                                      state.get("context"), title=d.title, notes=d.notes, focus=state.get("focus"),
                                      why=state.get("answer_type") == "why",
                                      redo="\n".join(x for x in (state.get("redo"), state.get("correction_note")) if x) or None)
        # seen live: at temperature 0 the model resent the same rejected query up to 13 times; each repeat warms the next try
        tried = [(s["action"], *(str(s["args"].get(k) or "") for k in ("sql", "table", "column", "value"))) for s in state["steps"]]
        repeats = len(tried) - len(set(tried))
        res = await d.sql_llm.complete_structured(msgs, AgentStep, name="agent_step",
                                                  temperature=min(0.9, 0.2 + 0.3 * repeats) if repeats else None,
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
        if not v.ok and v.issues[0].rule == "unknown_column":
            fixed, fixes = fix_qualifiers(sql_text, d.catalog)
            v2 = validate_sql(fixed, d.catalog.column_map(), max_rows=d.max_rows, allowed_schema=d.catalog.schema) if fixes else None
            if v2 is not None and v2.ok:
                v = v2
                attempt["autofix"] = fixes
                step["autofix"] = fixes
        if not v.ok:
            issue = v.issues[0]
            attempt.update(rule=issue.rule, error=issue.message)
            if issue.rule in REWRITABLE_RULES and not any(x.get("rule") in REWRITABLE_RULES for x in attempts[:-1]):
                # seen live: stuck on a broken query, the model wrote CREATE TABLE and the user was told THEIR request was blocked
                step.update(observation=f"Not run: {issue.message} You can only read. Write one single SELECT; put intermediate "
                                        "results in a WITH clause or a subquery.", status="blocked")
                return upd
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
        rejected = state.get("rejected_sql")
        if rejected and "same_as_rejected" not in state["warned"] and same_query(v.sql or sql_text, rejected):
            # seen live: "i meant drivers not a team" re-ran the exact query whose answer the user had just rejected
            attempt.update(rule="same_as_rejected", error="Same query as the answer the user corrected.")
            upd["warned"] = [*state["warned"], "same_as_rejected"]
            step.update(observation="Not run: this is the same query as the answer the user just said was wrong. Change what "
                                    "they objected to (read their message again) and write a different query.", status="failed")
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
        if r.rows and not any(c.severity == "blocking" for c in checks):
            gap = topic_gap(state["standalone"], query_tables(v.sql or sql_text, d.catalog)[0], d.catalog)
            if gap:
                checks.append(Check("topic_mismatch", "warning",
                                    f"The question is about {', '.join(gap)}, but the query doesn't read {'it' if len(gap) == 1 else 'them'}.",
                                    f"Query {', '.join(d.catalog.schema + '.' + t for t in gap)} (join along the references), or use "
                                    "not_in_data if the data has no such information. Don't answer from an unrelated table."))
            distinct = len({tuple(map(str, row)) for row in r.rows})
            if len(r.rows) > 1 and distinct < len(r.rows) and all(t not in ("int", "float", "numeric") for t in r.types):
                checks.append(Check("duplicate_rows", "warning",
                                    f"The result repeats rows: {len(r.rows)} rows but only {distinct} distinct "
                                    f"(e.g. {', '.join(map(str, r.rows[0]))[:80]} appears more than once).",
                                    "Use SELECT DISTINCT, or GROUP BY, so each answer appears once."))
            measures = [i for i, t in enumerate(r.types) if t in ("int", "float", "numeric") and not is_identifier(r.columns[i])]
            if (LIST_REQ.search(state["standalone"]) and len(r.rows) == 1 and len(r.columns) == 1
                    and r.types[0] in ("int", "float", "numeric")):
                # seen live: "List the superheroes" answered with COUNT(*) = 750, twice
                checks.append(Check("count_not_list", "warning", "The question asks to list the items, but the result is a single number.",
                                    "Return the items themselves (their names, one row each, ordered); the row count shows how many."))
            if len(r.rows) > 1 and not measures and RANKING.search(state["standalone"]):
                # seen live: "which products were cancelled most often?" returned names only, and the summary then
                # invented "cancelled 10 times each" (10 was the number of rows)
                checks.append(Check("missing_measure", "warning", "The result lists the items but not the numbers that rank them.",
                                    "Return the count or total next to each item (e.g. COUNT(*) AS cancellations) and order by it."))
            bare = ids_only(state["standalone"], r.columns, r.types, d.catalog)
            if bare:
                checks.append(Check("ids_only", "warning", f"The result shows only {', '.join(bare)}, not what the question asks for by name.",
                                    name_hint(bare[0], d.catalog)))
            for b in bad_joins(v.sql or sql_text, d.catalog):
                checks.append(Check("bad_join", "warning", b.message(), b.hint()))
            tie = await tie_info(v.sql or sql_text, r.columns, r.rows, d)
            res["tie"] = tie
            if tie:
                checks.append(Check("tied_top", "warning",
                                    f"{tie['count']} rows share the top value {tie['value']} in {tie['column']}: "
                                    "LIMIT 1 picked one of them arbitrarily.",
                                    f"Return all of them (e.g. WHERE {tie['column']} = the maximum), "
                                    "or accept_result and the answer will say it's a tie."))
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
        verdict = await meaning_verdict(state, v.sql or sql_text, res)
        if verdict and verdict["verdict"] == "mismatch" and "meaning_mismatch" not in state["warned"] and queries < d.max_queries:
            upd["warned"] = [*state["warned"], "meaning_mismatch"]
            upd["candidate"] = {"sql": v.sql, "result": res, "draft": upd["draft"]}
            upd["meaning"] = verdict
            upd["checks"] = [*upd["checks"], Check("meaning_mismatch", "warning", verdict["problem"], verdict["fix_hint"]).__dict__]
            step.update(observation=f"Result {preview}\nWarnings: The result doesn't answer the question: {verdict['problem']} "
                                    f"{verdict['fix_hint']}\nFix the query, or accept_result if it does answer it.", status="warning")
            return upd
        if verdict and verdict["verdict"] != "matches" and len(verdict["readings"]) >= 2 and not state.get("answering"):
            # two meanings, or still a different question after one repair: the user decides (the best guess is kept)
            step.update(observation=f"Result {preview}\nAsked the user: {verdict['problem']}", status="ok")
            return {**upd, **ask_user(verdict, v.sql, res)}
        step.update(observation=f"Result {preview}", status="ok")
        upd.update(sql_to_run=v.sql, result=res, outcome="completed")
        if verdict and verdict["verdict"] == "mismatch":
            # nothing to offer the user: answer, and say plainly what the check doubts
            note = f"This answer may not match your question exactly: {verdict['problem']}"
            upd["notice"] = f"{state['notice']} {note}" if state.get("notice") else note
        return upd

    async def meaning_verdict(state: AnalystState, sql_text: str, res: dict[str, Any]) -> dict[str, Any] | None:
        """The model's verdict on whether the query answers the question, from a code-built description of the query. None
        when the check is off, the query is trivial, or the model call fails (an answer never fails because of it)."""
        if not d.meaning_check or is_trivial(sql_text):
            return None
        description = describe_sql(sql_text, d.catalog, d.max_rows)
        if not description:
            return None
        try:
            out = await d.llm.complete_structured(prompts.meaning_messages(state["standalone"], description, res["columns"], res["rows"],
                                                                           res["row_count"]), MeaningCheck, name="check_meaning")
        except Exception:   # noqa: BLE001 - the check is an addition
            log.warning("meaning_check_failed")
            return None
        await _usage(state["analysis_id"], out)
        m = out.output
        readings = list(dict.fromkeys(r.strip() for r in m.readings if r.strip()))[:3]
        verdict = m.verdict
        if verdict == "ambiguous" and (len(readings) < 2 or state.get("answering")):
            verdict = "matches"    # nothing to choose between, or the user has just chosen: go with it
        v = {"verdict": verdict, "problem": m.problem.strip() or "The result may not answer the question as asked.",
             "fix_hint": m.fix_hint.strip(), "question": m.question_for_user.strip(), "readings": readings, "description": description}
        async with session_scope() as s:
            await events.add(s, state["analysis_id"], "thought", None, "done", phase="meaning", text=f"Meaning check: {verdict}. {m.thought}")
        return v

    def ask_user(verdict: dict[str, Any], sql_text: str | None, res: dict[str, Any] | None) -> dict[str, Any]:
        """End the turn with one question for the user; the best guess (query and rows) stays visible below it."""
        options = verdict["readings"]
        if verdict["verdict"] == "ambiguous":
            msg = verdict["question"] or f"Your question can be read more than one way: {verdict['problem']}"
        else:
            msg = f"I'm not sure this answers your question: {verdict['problem']} Which do you mean?"
        out: dict[str, Any] = {"outcome": "needs_clarification", "error_code": "ask_user", "answer_type": "ask_user",
                               "draft": {"clarification": msg}, "suggestions": options, "meaning": verdict}
        if sql_text and res:
            out.update(sql_to_run=sql_text, result=res)
        return out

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
            if step.get("autofix"):
                step["observation"] = (f"Auto-corrected the column reference ({'; '.join(step['autofix'])}): that column is in the "
                                       f"other table.\n{step['observation']}")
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
            meaning = state.get("meaning")
            strict = [c for c in state.get("checks") or [] if c.get("code") in STRICT_WARNINGS]
            if cand and strict and not any(s["action"] == "accept_result" for s in state["steps"]):
                # these warnings mean the numbers are very likely wrong for a normal business question: one refusal first
                step.update(observation=f"Not accepted yet: {strict[0]['message']} {strict[0]['hint']} Rewrite the query. "
                                        "Only accept again if the question explicitly asks for cancellations, postage or raw lines.",
                            status="failed")
            elif cand and meaning and meaning.get("verdict") == "mismatch" and len(meaning.get("readings") or []) >= 2 \
                    and not state.get("answering"):
                # the meaning check said the result answers another question and the agent keeps it: the user decides
                step.update(observation=f"Asked the user: {meaning['problem']}", status="ok")
                asked = ask_user(meaning, cand["sql"], cand["result"])
                upd.update(asked, draft={**cand["draft"], **asked["draft"]})
            elif cand:
                step.update(observation=f"Accepted the previous result: {p.get('message') or 'warning does not apply'}", status="ok")
                upd.update(sql_to_run=cand["sql"], result=cand["result"], draft=cand["draft"], outcome="completed")
            else:
                step.update(observation="There is no result to accept yet. Run a query.", status="failed")
        elif action == "not_in_data":
            msg = (p.get("message") or "").strip() or "The data doesn't hold the information this question needs."
            executed = any(s["action"] == "run_query" and s["status"] in ("ok", "warning", "empty", "confirmed_absent")
                           for s in state["steps"])
            refused = any(s["action"] == "not_in_data" for s in state["steps"])
            if state.get("redo") and not executed and not refused:
                # seen live: "list them out" asked again was refused as "already answered"; a repeat is never missing data
                step.update(observation="Not accepted: this question was answered from the data in an earlier turn, so the data "
                                        "holds it. The user asked again: run the query and answer it.", status="failed")
            elif ran_query and not executed and not refused:
                # seen live: ten rejected `c.name` queries, then "customer 14646 does not exist" (it does). Rejections are
                # mistakes in the SQL, not evidence about the data: one refusal, then the agent may insist.
                step.update(observation="Not accepted: no query has run successfully yet, so nothing shows the data is missing. "
                                        "The errors so far are in the SQL. Fix the query using the columns the hints list.",
                            status="failed")
            else:
                step.update(observation=msg, status="not_in_data")
                upd.update(outcome="needs_clarification", error_code="not_in_data", draft={"clarification": msg})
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

    async def pick_chart(state: AnalystState, r: dict[str, Any], chart: dict[str, Any]) -> dict[str, Any]:
        """The chart agent: the model picks among the charts code found VALID for this data, never outside them."""
        options = {t: f"{LABEL[t]}: {WHY_CHART[t]}" for t in chart["alternatives"] if t != "table"}
        roles = [c.role for c in profile(r["columns"], r["types"], r["rows"])]
        try:
            res = await d.llm.complete_structured(prompts.chart_messages(state["standalone"], r["columns"], roles, r["rows"], options,
                                                                         chart["type"]), ChartPick, name="choose_chart")
        except Exception:   # noqa: BLE001 - the rule-based chart stands when the model call fails
            return chart
        await _usage(state["analysis_id"], res)
        pick = normalise_type(res.output.chart) or res.output.chart
        if pick not in options or pick == chart["type"]:
            return {**chart, "picked_by": "rules"}
        reason = res.output.reason.strip().rstrip(".") or WHY_CHART[pick]
        return {**chart, "type": pick, "reason": f"{LABEL[pick]}: {reason[0].lower() + reason[1:]}.", "picked_by": "agent",
                "rule_choice": chart["type"]}

    async def result_insights(sql_text: str, r: dict[str, Any]) -> list[dict[str, Any]]:
        try:
            scope, coverage, additive = await insight_context(sql_text, r["columns"], r["rows"], d)
            return [i.as_dict() for i in compute_insights(r["columns"], r["types"], r["rows"], scope=scope, coverage=coverage,
                                                          additive=additive)]
        except Exception:   # noqa: BLE001 - insights are an addition; an answer never fails because of them
            log.warning("insights_failed", error_type="insight_error")
            return []

    @node("explain_results")
    async def explain_results(state: AnalystState) -> dict:
        r = state["result"] or {}
        diag = state.get("diagnosis") or {}
        confirmed = bool(state.get("absent")) and diag.get("verdict") == "confirmed_absent"
        chart = choose_chart(r["columns"], r["types"], r["rows"], state["standalone"])
        if d.chart_agent and not confirmed and len([t for t in chart["alternatives"] if t != "table"]) >= 3:
            chart = await pick_chart(state, r, chart)
        if confirmed:
            evidence = [p["note"].replace("absent: ", "") for p in diag.get("probes", []) if p.get("note")] or \
                       [f"{p['label']}: {p['count']} rows" for p in diag.get("probes", [])[:4]]
            summary = f"There is no matching data. {diag.get('summary', '')}".strip()
            table_only = {"type": "table", "alternatives": ["table"]}
            return {"result": {**r, "chart": table_only, "summary": summary, "key_findings": evidence[:4], "summary_source": "computed"},
                    "outcome": "completed", "_summary": "No data (proven)"}
        facts = compute_facts(r["columns"], r["types"], r["rows"])
        insights = await result_insights(state.get("sql_to_run") or "", r)
        res = await d.llm.complete_structured(prompts.summary_messages(state["standalone"], state.get("sql_to_run") or "", r["columns"],
                                                                       r["rows"], r["truncated"], facts_text(facts),
                                                                       why=state.get("answer_type") == "why",
                                                                       insights=insights_text(insights)),
                                              ResultSummary, name="explain_results",
                                              on_delta=streamer(state["analysis_id"], "summary", "explain"))
        await _usage(state["analysis_id"], res)
        summary, findings, source = res.output.summary, res.output.key_findings, "model"
        extra = allowed_numbers(insights)
        if not summary_is_grounded(" ".join([summary, *findings]), r["rows"], facts, extra):
            summary, findings, source = (fallback_summary(state["standalone"], facts, r["columns"], r["types"], r["rows"], insights),
                                         [], "computed")
        for cav in (i for i in insights if i["caveat"]):
            # an incomplete month must never read as a drop: the caveat is stated even if the model left it out
            said = summary + " ".join(findings)
            stated = (fmt(cav["numbers"][1]) in said) if cav["kind"] == "cut_off" else bool(PARTIAL_WORDS.search(said))
            if not stated and cav["text"] not in summary:
                summary = f"{summary} {cav['text']}"
        tie = r.get("tie")
        if tie and "tie" not in summary.lower():
            summary = (f"{summary} Note: this is a tie: {tie['count']} rows share the top {tie['column']} of {tie['value']}, "
                       "and this is only one of them.")
        return {"result": {**r, "chart": chart, "summary": summary, "key_findings": findings, "summary_source": source,
                           "insights": insights},
                "outcome": "completed", "_summary": f"Chart: {chart['type']}; summary {source}; {len(insights)} insights"}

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
    # out of budget with a (warned) result: it still needs its chart and summary
    g.add_conditional_edges("give_up", lambda s: "explain_results" if s.get("outcome") == "completed" and s.get("result") else END,
                            {"explain_results": "explain_results", END: END})
    return g
