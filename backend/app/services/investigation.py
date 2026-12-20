"""Is this result believable, and if it is empty, is the data REALLY not there?

`check_result` flags results that ran fine but are probably wrong (empty, all-NULL, negative revenue from cancellations,
guest customers counted as one customer...).

`diagnose_empty` takes an empty query apart, deterministically (no model involved), until it can say WHY it is empty:
  1. Count the rows the FROM/JOINs produce with no filters (a join on the wrong key yields nothing).
  2. Count each WHERE filter on its own. A filter that matches nothing is the culprit; then
     - text values: look for the value in that column (case-insensitive, contains, word by word) and then in every text
       column of every table. A near spelling ('UK' -> 'United Kingdom') is a fix the agent must retry with;
     - dates/numbers: compare with the column's real min/max ('2012' when the data ends 2011-12-09).
  3. If every filter matches rows alone but not together, drop each one in turn to show which combination is empty.
  4. If the WHERE matches rows but HAVING removes every group, report the best value that does exist.
Verdict: `culprit_found` (retry with the suggestions), `confirmed_absent` (proven: the answer is "no data", with the
evidence), or `inconclusive` (keep investigating with the tools).
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from .data_tools import NUM_TYPES, TIME_TYPES, DataTools, ToolError
from .intent import grounded
from .query_executor import QueryError
from .sql_validator import validate_sql

MONEY = re.compile(r"(revenue|sales|total|amount|spend|value|gbp|price)", re.I)


@dataclass
class Check:
    code: str
    severity: str        # blocking: the agent must keep going | warning: one chance to fix or explicitly accept
    message: str
    hint: str = ""


def check_result(sql: str, columns: list[str], types: list[str], rows: list[list[Any]], question: str = "") -> list[Check]:
    out: list[Check] = []
    if not rows:
        return [Check("empty_result", "blocking", "The query returned no rows.")]
    if all(v is None for r in rows for v in r):
        return [Check("null_result", "blocking", "Every value in the result is NULL (an aggregate over zero matching rows).",
                      "The filters matched nothing; inspect the filter values.")]
    if (len(rows) == 1 and re.search(r"\bwhere\b", sql, re.I) and any(t in {"int", "float", "numeric"} for t in types)
            and all(v == 0 for v, t in zip(rows[0], types, strict=False) if t in {"int", "float", "numeric"})):
        return [Check("zero_result", "blocking", "Every number in the result is 0: the filters most likely matched no rows.",
                      "Check that the filter values exist before answering 0.")]
    if len(rows) == 1 and any(v is None for v in rows[0]):
        nulls = [c for c, v in zip(columns, rows[0], strict=False) if v is None]
        # seen live: guest buyers (customer_id NULL) topped "which customer spent the most"; that is a real group of rows
        # without a label, not a filter that matched nothing
        grouped = re.split(r"\bgroup\s+by\b", sql, flags=re.I)[1:]
        unlabelled = [c for c in nulls if any(re.search(rf"\b{re.escape(c)}\b", re.split(r"\b(order\s+by|having|limit)\b|\)", g, flags=re.I)[0], re.I)
                                              for g in grouped)]
        if len(unlabelled) < len(nulls):
            return [Check("null_result", "blocking", f"{', '.join(nulls)} came back NULL: the filters behind it matched no rows.",
                          "Inspect the filter values for that part of the query.")]
        out += [Check("null_group", "warning", f"The only row is the group WITHOUT a {c} (NULL), so it names nothing.",
                      f"Keep the query as it is and add WHERE {c} IS NOT NULL.") for c in unlabelled if c.lower() != "customer_id"]
    low_sql, q = sql.lower(), question.lower()
    about_cancel = any(w in q for w in ("cancel", "return", "refund"))
    for i, c in enumerate(columns):
        if types[i] in {"int", "float", "numeric"} and MONEY.search(c) and any(isinstance(r[i], (int, float)) and r[i] < 0 for r in rows):
            if not about_cancel:
                out.append(Check("negative_totals", "warning", f"Column {c} has negative values.",
                                 "Cancellations have negative quantities; use retail.sales or filter NOT is_cancellation."))
            break
    if ("invoice_lines" in low_sql and "is_cancellation" not in low_sql and "sales" not in re.findall(r"retail\.(\w+)", low_sql)
            and not about_cancel and re.search(r"\b(sum|avg)\s*\(", low_sql)):
        out.append(Check("cancellations_included", "warning", "Totals are computed from raw invoice_lines without excluding cancellations.",
                         "Use the retail.sales view (valid sales only) unless the question is about cancellations."))
    for i, c in enumerate(columns):
        if c.lower() == "customer_id" and any(r[i] is None for r in rows) and "guest" not in q:
            out.append(Check("guest_customers", "warning", "The result groups guest buyers (customer_id NULL) as one customer.",
                             "Keep the query as it is and add WHERE customer_id IS NOT NULL."))
            break
    return out


@dataclass
class Probe:
    label: str
    count: int | None = None
    sql: str | None = None
    note: str = ""


@dataclass
class Diagnosis:
    verdict: str = "inconclusive"              # culprit_found | confirmed_absent | inconclusive
    summary: str = ""
    probes: list[Probe] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    searched: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    def text(self) -> str:
        lines = [f"Diagnosis: {self.verdict}. {self.summary}"]
        lines += [f"- {p.label}: {p.count if p.count is not None else '?'} rows{(' - ' + p.note) if p.note else ''}" for p in self.probes]
        if self.suggestions:
            lines.append("Suggestions: " + " | ".join(self.suggestions))
        return "\n".join(lines)


def _conjuncts(e: Any) -> list[exp.Expression]:
    e = e.unnest() if isinstance(e, exp.Paren) else e
    if isinstance(e, exp.And):
        return _conjuncts(e.left) + _conjuncts(e.right)
    return [e]


def _aliases(sel: exp.Select) -> dict[str, str]:
    """alias (or bare name) -> table name for the tables in this SELECT's FROM/JOINs."""
    m: dict[str, str] = {}
    for t in sel.find_all(exp.Table):
        if t.find_ancestor(exp.Select) is not sel:
            continue
        m[(t.alias_or_name or t.name).lower()] = t.name.lower()
        m[t.name.lower()] = t.name.lower()
    return m


class Diagnoser:
    def __init__(self, tools: DataTools, max_rows: int = 500, max_filters: int = 8):
        self.tools, self.max_rows, self.max_filters = tools, max_rows, max_filters
        self.cat = tools.catalog

    async def _count(self, q: exp.Select) -> tuple[int | None, str]:
        text = q.sql(dialect="postgres")
        v = validate_sql(text, self.cat.column_map(), max_rows=self.max_rows, allowed_schema=self.cat.schema)
        if not v.ok:
            return None, text
        try:
            r = await self.tools.ex.run(v.sql or text, max_rows=1)
        except QueryError:
            return None, text
        return (int(r.rows[0][0]) if r.rows and r.rows[0][0] is not None else 0), text

    def _column_of(self, cond: exp.Expression, sel: exp.Select) -> tuple[str, str, str] | None:
        """(table, column, type) for the first column the filter tests."""
        col = cond.find(exp.Column)
        if col is None:
            return None
        aliases = _aliases(sel)
        names = [aliases.get(col.table.lower(), col.table.lower())] if col.table else list(dict.fromkeys(aliases.values()))
        for t in names:
            tbl = self.cat.tables.get(t)
            if tbl:
                for c in tbl.columns:
                    if c.name == col.name.lower():
                        return t, c.name, c.type
        return None

    async def diagnose(self, sql: str, depth: int = 0, question: str | None = None) -> Diagnosis:
        """`question` (the user's) decides which values an absence can be proven for; the diagnoser itself is stateless."""
        d = Diagnosis()
        try:
            tree = sqlglot.parse_one(sql, read="postgres")
        except SqlglotError:
            d.summary = "The query could not be parsed for diagnosis."
            return d
        # the main query's filters, not a subquery that sits inside another filter (those are diagnosed recursively)
        sels = [s for s in tree.find_all(exp.Select) if (s.args.get("where") or s.args.get("having")) and not s.find_ancestor(exp.Where)]
        if not sels:
            sels = [s for s in tree.find_all(exp.Select) if s.args.get("from")][:1]
        if not sels:
            d.summary = "No table to inspect."
            return d
        sel = sels[0]
        base = sel.copy()
        for k in ("where", "group", "having", "order", "limit", "offset", "distinct", "qualify"):
            base.set(k, None)
        base.set("expressions", [exp.Count(this=exp.Star())])
        if tree.args.get("with") and not base.args.get("with") and sel is not tree:
            base.set("with", tree.args["with"].copy())

        def with_where(conds: list[exp.Expression]) -> exp.Select:
            q = base.copy()
            if conds:
                q.set("where", exp.Where(this=exp.and_(*[c.copy() for c in conds])))
            return q

        unfiltered, text = await self._count(with_where([]))
        d.probes.append(Probe("rows before any filter (FROM + JOINs)", unfiltered, text))
        if unfiltered == 0:
            await self._diagnose_joins(sel, d)
            return d
        conds = _conjuncts(sel.args["where"].this) if sel.args.get("where") else []
        conds = conds[: self.max_filters]
        together, text = await self._count(with_where(conds)) if conds else (unfiltered, "")
        if conds:
            d.probes.append(Probe("rows matching all filters together", together, text))
        if together and together > 0:
            if sel.args.get("having"):
                await self._diagnose_having(sel, d, together)
            else:
                d.summary = (f"{together:,} rows match the filters, so the emptiness comes from later steps "
                             "(aggregation, LIMIT/OFFSET or outer query).")
            return d

        zero: list[exp.Expression] = []
        for c in conds:
            n, text = await self._count(with_where([c]))
            d.probes.append(Probe(f"filter alone: {c.sql(dialect='postgres')}", n, text))
            if n == 0:
                zero.append(c)
        if zero:
            proven = 0
            for c in zero:
                proven += await self._explain_filter(c, sel, d, depth, question)
            if d.suggestions and d.verdict != "confirmed_absent":
                d.verdict = "culprit_found"
                d.summary = "A filter matches no rows, but similar values exist. Retry using the suggested values."
            elif proven == len(zero):
                d.verdict = "confirmed_absent"
                d.summary = "Proven absent: " + "; ".join(p.note for p in d.probes if p.note.startswith("absent")).replace("absent: ", "")
            else:
                d.summary = "A filter matches nothing and no alternative was found automatically; inspect the column's values."
            return d
        # every filter matches rows alone, but not together: find the clash
        clashes = []
        for i, c in enumerate(conds):
            n, text = await self._count(with_where(conds[:i] + conds[i + 1:]))
            d.probes.append(Probe(f"all filters except: {c.sql(dialect='postgres')}", n, text))
            if n:
                clashes.append(c.sql(dialect="postgres"))
        d.verdict = "confirmed_absent"
        d.summary = ("Each filter matches rows on its own, but no row satisfies all of them together"
                     + (f" (dropping {' or '.join(clashes)} would return rows)." if clashes else "."))
        return d

    async def _explain_filter(self, cond: exp.Expression, sel: exp.Select, d: Diagnosis, depth: int = 0,
                              question: str | None = None) -> int:
        """Returns 1 if the filter's emptiness is PROVEN (value absent everywhere / out of the data's range)."""
        sub = cond.find(exp.Select)
        if sub is not None and depth < 2:
            # e.g. country_id = (SELECT country_id FROM countries WHERE name = 'India'): the subquery is what finds nothing
            nested = await self.diagnose(sub.sql(dialect="postgres"), depth + 1, question)
            d.probes += [Probe(f"subquery: {p.label}", p.count, p.sql, p.note) for p in nested.probes]
            d.suggestions += nested.suggestions
            d.searched += nested.searched
            if nested.verdict == "confirmed_absent":
                return 1
            if nested.suggestions:
                return 0
        where = self._column_of(cond, sel)
        strings = [lit.this for lit in cond.find_all(exp.Literal) if lit.is_string]
        numbers = [lit.this for lit in cond.find_all(exp.Literal) if not lit.is_string]
        if where and where[2] in TIME_TYPES | NUM_TYPES:
            pt, pc, _ = where
            prof = (await self.tools.column_profile(pt, pc)).data
            lo, hi = prof.get("min"), prof.get("max")
            vals = strings + numbers
            note = f"{pt}.{pc} ranges from {lo} to {hi}"
            out = self._outside(vals, lo, hi, where[2] in TIME_TYPES)
            if out and question and where[2] in TIME_TYPES and not any(grounded(str(x), question) for x in vals):
                out = False       # a date the model picked, not one the user asked about: proves nothing about the question
                d.suggestions.append(f"The date filter {', '.join(map(str, vals))} is outside the data ({lo} to {hi}) and the question "
                                     "doesn't ask for it; use the period the question asks for.")
            d.probes.append(Probe(f"range of {pt}.{pc}", prof.get("rows"), note=("absent: " if out else "") + note
                                  + (f"; {', '.join(map(str, vals))} is outside it" if out else "")))
            d.searched.append(f"{pt}.{pc} range")
            if out:
                return 1
            return 0
        if not strings:
            return 0
        proven = 0
        for raw in strings:
            value = raw.strip("%").replace("%", " ").replace("_", " ").strip()
            if not value:
                continue
            if question and not grounded(value, question):
                # the model invented this value (e.g. a stock code for "the regency cakestand"): its absence proves nothing
                d.probes.append(Probe(f"is '{value}' from the question?", None,
                                      note=f"'{value}' is not in the question, so the model chose it; it can't prove the answer absent"))
                d.suggestions.append(f"'{value}' was chosen by the model, not asked for. Search for the question's own words "
                                     "with find_value (e.g. the product or country name as the user wrote it).")
                continue
            t: str | None = where[0] if where else None
            c: str | None = where[1] if where else None
            obs = None
            if t and c:
                try:
                    obs = await self.tools.find_value(value, t, c)
                except ToolError:
                    obs = None
                d.searched.append(f"{t}.{c}")
            if obs is None or not obs.found:
                obs_all = await self.tools.find_value(value)
                d.searched += obs_all.data.get("searched", [])
                if obs_all.found:
                    hit = obs_all.data["hits"][0]
                    m = hit["matches"][0]
                    how = str(obs_all.data.get("match", ""))
                    # a real substitute is the WHOLE value (or its abbreviation/alias) in another column, e.g. a country
                    # filtered on the wrong column. 'India' inside 'COWBOYS AND INDIANS BIRTHDAY CARD' is not one.
                    multi_word = len(re.findall(r"[A-Za-z0-9]{3,}", value)) >= 2      # a whole phrase, not one word inside other text
                    whole = how in ("exact", "initials", "all words") or how.startswith("alias") or (how == "contains" and multi_word)
                    queried = self.tools.catalog.tables.get(t) if t else None
                    if whole and t and hit["column"] == c and queried is not None and queried.kind == "view":
                        # only a VIEW filters rows out by design; for a base table the value simply lives in another
                        # table (seen live: employee 'Jane Peacock' searched in customer.first_name), so retry there
                        note = f"'{value}' exists in {hit['table']}.{c} ({m[1]:,} rows) but not in {t}"
                        d.probes.append(Probe(f"look for '{value}' elsewhere", m[1],
                                              note=f"absent: {note} (rows there are excluded by the view's rules)"))
                        proven += 1
                        continue
                    if whole or not (t and c):
                        d.probes.append(Probe(f"look for '{value}' in all text columns", m[1], note=obs_all.text))
                        d.suggestions.append(f"'{value}' is not a value of {t}.{c}; it occurs in {hit['table']}.{hit['column']}: "
                                             + ", ".join(repr(x[0]) for x in hit["matches"][:3]))
                        continue
                    inside = ", ".join(f"{h['table']}.{h['column']} {h['matches'][0][0]!r}" for h in obs_all.data["hits"][:2])
                    d.probes.append(Probe(f"look for '{value}' in every text column", 0,
                                          note=f"absent: '{value}' is not a value anywhere in the data (the text only appears inside "
                                               f"unrelated values: {inside})"))
                    proven += 1
                    continue
                d.probes.append(Probe(f"look for '{value}' in every text column", 0, note=f"absent: '{value}' does not occur anywhere in the data"))
                proven += 1
                continue
            vals = obs.data["hits"][0]["matches"]
            exact = [v for v, _ in vals if str(v).lower() == value.lower()]
            d.probes.append(Probe(f"look for '{value}' in {t}.{c}", sum(n for _, n in vals), note=obs.text))
            if exact and exact[0] != value:
                d.suggestions.append(f"use {c} = '{exact[0]}' (exact spelling/case in the data)")
            else:
                d.suggestions.append(f"{t}.{c} has " + ", ".join(f"'{v}' ({n:,})" for v, n in vals[:4]) + f" — use one of these instead of '{raw}'")
        return proven

    @staticmethod
    def _outside(vals: list[str], lo: Any, hi: Any, temporal: bool) -> bool:
        if lo is None or hi is None:
            return False
        # the filter already matched 0 rows on its own, so any literal outside the column's real range explains it
        for v in vals:
            s = str(v)
            if temporal:
                if re.fullmatch(r"\d{4}", s):                       # EXTRACT(year FROM ...) = 2012
                    if s < str(lo)[:4] or s > str(hi)[:4]:
                        return True
                elif re.match(r"\d{4}-\d{2}-\d{2}", s) and (s[:10] > str(hi)[:10] or s[:10] < str(lo)[:10]):
                    return True
            else:
                try:
                    x = float(s)
                except ValueError:
                    continue
                if x > float(hi) or x < float(lo):
                    return True
        return False

    async def _diagnose_joins(self, sel: exp.Select, d: Diagnosis) -> None:
        for t in dict.fromkeys(_aliases(sel).values()):
            if t in self.cat.tables:
                n = (await self.tools.describe_table(t)).data["row_count"]
                d.probes.append(Probe(f"rows in {t}", n))
        empty = [p for p in d.probes[1:] if p.count == 0]
        if empty:
            d.verdict, d.summary = "confirmed_absent", "A table used by the query is empty."
        else:
            d.summary = "Every table has rows but the JOINs produce none: the join keys don't match. Check the join columns."

    async def _diagnose_having(self, sel: exp.Select, d: Diagnosis, matched: int) -> None:
        having = sel.args["having"].this
        d.verdict = "confirmed_absent"
        d.summary = f"{matched:,} rows match the filters, but no group satisfies HAVING {having.sql(dialect='postgres')}."
        if isinstance(having, (exp.GT, exp.GTE, exp.LT, exp.LTE)):
            best = sel.copy()
            for k in ("having", "limit", "offset", "order"):
                best.set(k, None)
            agg = having.left.copy()
            best.set("expressions", [agg.as_("best")])
            desc = isinstance(having, (exp.GT, exp.GTE))
            best.set("order", exp.Order(expressions=[exp.Ordered(this=exp.column("best"), desc=desc)]))
            best.set("limit", exp.Limit(expression=exp.Literal.number(1)))
            v = validate_sql(best.sql(dialect="postgres"), self.cat.column_map(), max_rows=1, allowed_schema=self.cat.schema)
            if v.ok:
                try:
                    r = await self.tools.ex.run(v.sql or "", max_rows=1)
                    if r.rows:
                        which = "highest" if desc else "lowest"
                        d.probes.append(Probe("best value that exists", None, note=f"{which} {agg.sql(dialect='postgres')} is {r.rows[0][0]}"))
                except QueryError:
                    pass
