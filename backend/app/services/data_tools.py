"""Read-only inspection tools the agent can call to look INTO the data, not just at the schema.

Every query here is composed in code: table/column names must exist in the live catalog and are quoted with
psycopg.sql.Identifier; user/model values are always bind parameters. Everything runs through the same QueryExecutor as
the answer queries (SELECT-only `analyst_ro` role, READ ONLY transaction, statement timeout, rolled back).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from psycopg import sql

from ..shared.errors import AppError
from .query_executor import QueryExecutor
from .schema_inspector import Catalog

TEXT_TYPES = {"text", "character varying", "character", "varchar"}
NUM_TYPES = {"integer", "bigint", "smallint", "numeric", "real", "double precision"}
TIME_TYPES = {"timestamp without time zone", "timestamp with time zone", "date"}
STOPWORDS = {"the", "and", "for", "with", "from", "set", "of", "in", "a", "an", "to"}
# common names people use that the data spells differently (checked AFTER exact/contains/word search)
ALIASES = {"ireland": "EIRE", "republic of ireland": "EIRE", "holland": "Netherlands", "america": "USA", "united states": "USA",
           "us": "USA", "great britain": "United Kingdom", "britain": "United Kingdom", "england": "United Kingdom",
           "south africa": "RSA", "czechia": "Czech Republic"}
MAX_DISTINCT_SCAN = 5000


def initials(text: str) -> str:
    return "".join(w[0] for w in re.findall(r"[A-Za-z0-9]+", text)).upper()


class ToolError(AppError):
    def __init__(self, message: str):
        super().__init__("tool_error", message, 400)


@dataclass
class Observation:
    """What a tool saw. `text` goes back to the model (compact); `data` is shown in the UI."""
    text: str
    data: dict[str, Any] = field(default_factory=dict)
    found: bool | None = None        # find_value / probes: did the value exist anywhere?


def _fmt(v: Any) -> str:
    if isinstance(v, float):
        return f"{v:,.2f}"
    return str(v)


class DataTools:
    def __init__(self, catalog: Catalog, executor: QueryExecutor):
        self.catalog, self.ex = catalog, executor

    # ---------- name resolution (never trust model-supplied identifiers) ----------
    def table(self, name: str) -> str:
        t = (name or "").split(".")[-1].strip().strip('"').lower()
        if t not in self.catalog.tables:
            raise ToolError(f"Unknown table '{name}'. Tables: {', '.join(self.catalog.tables)}.")
        return t

    def column(self, table: str, name: str) -> tuple[str, str]:
        t = self.table(table)
        c = (name or "").split(".")[-1].strip().strip('"').lower()
        for col in self.catalog.tables[t].columns:
            if col.name == c:
                return col.name, col.type
        raise ToolError(f"Unknown column '{name}' in {t}. Columns: {', '.join(x.name for x in self.catalog.tables[t].columns)}.")

    def _rel(self, t: str) -> sql.Composed:
        return sql.SQL("{}.{}").format(sql.Identifier(self.catalog.schema), sql.Identifier(t))

    # ---------- tools ----------
    async def describe_table(self, table: str) -> Observation:
        t = self.table(table)
        tbl = self.catalog.tables[t]
        n = (await self.ex.run(sql.SQL("SELECT count(*) FROM {}").format(self._rel(t)))).rows[0][0]
        sample = await self.ex.run(sql.SQL("SELECT * FROM {} LIMIT 3").format(self._rel(t)), max_rows=3)
        cols = "; ".join(f"{c.name} {c.type}" + (f" ({c.description})" if c.description else "") for c in tbl.columns)
        rows = [dict(zip(sample.columns, r, strict=False)) for r in sample.rows]
        return Observation(f"{t}: {n:,} rows. Columns: {cols}. Sample rows: {rows}",
                           {"table": t, "row_count": n, "columns": [c.__dict__ for c in tbl.columns], "sample": sample.rows,
                            "sample_columns": sample.columns})

    async def rows(self, table: str, *, limit: int = 50, offset: int = 0, order_by: str | None = None, desc: bool = False,
                   filter_column: str | None = None, filter_value: str | None = None) -> dict[str, Any]:
        """One page of a table/view for the data browser, plus the total row count (with the filter applied).
        Text columns filter with ILIKE '%v%'; other columns with equality on the value cast to text."""
        t = self.table(table)
        rel = self._rel(t)
        where: sql.Composable = sql.SQL("")
        params: list[Any] = []
        flt = None
        if filter_column and filter_value not in (None, ""):
            c, typ = self.column(t, filter_column)
            v = str(filter_value)[:200]
            if typ in TEXT_TYPES:
                where = sql.SQL(" WHERE {c} ILIKE %s").format(c=sql.Identifier(c))
                params.append("%" + v.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%")
            else:
                where = sql.SQL(" WHERE {c}::text = %s").format(c=sql.Identifier(c))
                params.append(v)
            flt = {"column": c, "value": v}
        tbl = self.catalog.tables[t]
        order_col = self.column(t, order_by)[0] if order_by else (tbl.primary_key[0] if tbl.primary_key else tbl.columns[0].name)
        order = sql.SQL(" ORDER BY {c} {d} NULLS LAST").format(c=sql.Identifier(order_col), d=sql.SQL("DESC" if desc else "ASC"))
        total = (await self.ex.run(sql.SQL("SELECT count(*) FROM {t}").format(t=rel) + where, params)).rows[0][0]
        page = await self.ex.run(sql.SQL("SELECT * FROM {t}").format(t=rel) + where + order + sql.SQL(" LIMIT %s OFFSET %s"),
                                 [*params, limit, offset], max_rows=limit)
        return {"table": t, "columns": page.columns, "types": page.types, "rows": page.rows, "total": int(total), "limit": limit,
                "offset": offset, "order_by": order_col, "filter": flt}

    async def sample_rows(self, table: str, n: int = 5) -> Observation:
        t = self.table(table)
        n = max(1, min(int(n or 5), 10))
        r = await self.ex.run(sql.SQL("SELECT * FROM {} LIMIT %s").format(self._rel(t)), [n], max_rows=n)
        return Observation(f"{len(r.rows)} sample row(s) of {t}: " + "; ".join(str(dict(zip(r.columns, x, strict=False))) for x in r.rows),
                           {"table": t, "columns": r.columns, "rows": r.rows})

    async def distinct_values(self, table: str, column: str, limit: int = 25) -> Observation:
        t = self.table(table)
        c, _ = self.column(t, column)
        limit = max(1, min(int(limit or 25), 50))
        q = sql.SQL("SELECT {c} AS value, count(*) AS n FROM {t} GROUP BY {c} ORDER BY n DESC LIMIT %s").format(
            c=sql.Identifier(c), t=self._rel(t))
        r = await self.ex.run(q, [limit], max_rows=limit)
        total = (await self.ex.run(sql.SQL("SELECT count(DISTINCT {c}) FROM {t}").format(c=sql.Identifier(c), t=self._rel(t)))).rows[0][0]
        vals = ", ".join(f"{v!r} ({n:,})" for v, n in r.rows)
        return Observation(f"{t}.{c} has {total:,} distinct values; most common: {vals}",
                           {"table": t, "column": c, "distinct": total, "values": r.rows})

    async def column_profile(self, table: str, column: str) -> Observation:
        t = self.table(table)
        c, typ = self.column(t, column)
        ident, rel = sql.Identifier(c), self._rel(t)
        base = await self.ex.run(sql.SQL("SELECT count(*), count({c}), count(DISTINCT {c}) FROM {t}").format(c=ident, t=rel))
        total, non_null, distinct = base.rows[0]
        prof: dict[str, Any] = {"table": t, "column": c, "type": typ, "rows": total, "nulls": total - non_null, "distinct": distinct}
        text = f"{t}.{c} ({typ}): {total:,} rows, {total - non_null:,} NULL, {distinct:,} distinct"
        if typ in NUM_TYPES or typ in TIME_TYPES:
            mm = (await self.ex.run(sql.SQL("SELECT min({c}), max({c}) FROM {t}").format(c=ident, t=rel))).rows[0]
            prof.update(min=mm[0], max=mm[1])
            text += f"; min {_fmt(mm[0])}, max {_fmt(mm[1])}"
            if typ in NUM_TYPES:
                neg = (await self.ex.run(sql.SQL("SELECT count(*) FROM {t} WHERE {c} < 0").format(c=ident, t=rel))).rows[0][0]
                prof["negative"] = neg
                text += f"; {neg:,} negative"
        else:
            top = await self.ex.run(sql.SQL("SELECT {c}, count(*) FROM {t} GROUP BY {c} ORDER BY 2 DESC LIMIT 5").format(c=ident, t=rel), max_rows=5)
            prof["top"] = top.rows
            text += "; top values " + ", ".join(f"{v!r} ({n:,})" for v, n in top.rows)
        return Observation(text, prof)

    def _text_columns(self, table: str | None = None, column: str | None = None) -> list[tuple[str, str]]:
        if table and column:
            t = self.table(table)
            return [(t, self.column(t, column)[0])]
        tables = [self.table(table)] if table else [n for n, t in self.catalog.tables.items() if t.kind == "table"]
        return [(t, c.name) for t in tables for c in self.catalog.tables[t].columns if c.type in TEXT_TYPES]

    async def _search(self, cols: list[tuple[str, str]], pattern: str, limit: int = 5) -> list[dict[str, Any]]:
        hits = []
        for t, c in cols:
            q = sql.SQL("SELECT {c}, count(*) FROM {t} WHERE {c} ILIKE %s GROUP BY {c} ORDER BY 2 DESC LIMIT %s").format(
                c=sql.Identifier(c), t=self._rel(t))
            r = await self.ex.run(q, [pattern, limit], max_rows=limit)
            if r.rows:
                hits.append({"table": t, "column": c, "matches": r.rows})
        return hits

    async def find_value(self, value: str, table: str | None = None, column: str | None = None) -> Observation:
        """Where does this value (or something like it) actually occur? Exact (case-insensitive) → contains → each word."""
        v = (value or "").strip()
        if not v:
            raise ToolError("find_value needs a value to look for.")
        v = v[:100]
        esc = v.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
        cols = self._text_columns(table, column)
        tried: list[str] = []
        for label, pattern in (("exact", esc), ("contains", f"%{esc}%")):
            tried.append(f"{label} '{v}'")
            hits = await self._search(cols, pattern)
            if hits:
                return self._found(v, label, hits, tried)
        words = [w for w in re.findall(r"[A-Za-z0-9]{3,}", v) if w.lower() not in STOPWORDS]
        missing: list[str] = []
        if len(words) > 1:
            # every word must occur in the SAME value: 'UNICORN LAMP' is not 'WHITE BAMBOO RIBS LAMPSHADE'
            tried.append("all words " + " + ".join(f"'{w}'" for w in words))
            hits = await self._search_all(cols, words)
            if hits:
                return self._found(v, "all words", hits, tried)
            for w in words:
                if not await self._search(cols, f"%{w}%", limit=1):
                    missing.append(w)
        elif words and words[0].lower() != v.lower():
            tried.append(f"word '{words[0]}'")
            hits = await self._search(cols, f"%{words[0]}%")
            if hits:
                return self._found(v, f"word '{words[0]}'", hits, tried)
        alias = ALIASES.get(v.lower())
        if alias:
            tried.append(f"known alias '{alias}'")
            hits = await self._search(cols, alias.replace("%", r"\%"))
            if hits:
                return self._found(v, f"alias '{alias}'", hits, tried)
        if re.fullmatch(r"[A-Za-z]{2,5}", v):    # an abbreviation: 'UK' -> 'United Kingdom'
            tried.append(f"initials '{v.upper()}'")
            hits = await self._initials(cols, v.upper())
            if hits:
                return self._found(v, "initials", hits, tried)
        if re.fullmatch(r"-?\d+", v):          # an id or number: look in integer columns too
            for t, tbl in self.catalog.tables.items():
                if table and t != self.table(table):
                    continue
                for c in tbl.columns:
                    if c.type in {"integer", "bigint", "smallint"} and tbl.kind == "table":
                        tried.append(f"{t}.{c.name} = {v}")
                        n = (await self.ex.run(sql.SQL("SELECT count(*) FROM {t} WHERE {c} = %s").format(
                            t=self._rel(t), c=sql.Identifier(c.name)), [int(v)])).rows[0][0]
                        if n:
                            return self._found(v, "number", [{"table": t, "column": c.name, "matches": [[int(v), n]]}], tried)
        where = f"{table}.{column}" if table and column else (table or "all text columns of all tables")
        why = f" The word(s) {', '.join(repr(w) for w in missing)} occur nowhere there, so no value can match." if missing else ""
        return Observation(f"'{v}' was NOT found in {where} (tried: {'; '.join(tried)}).{why} "
                           "Do not widen the filter to a partial match: that would answer a different question.",
                           {"value": v, "searched": [f"{t}.{c}" for t, c in cols], "tried": tried, "hits": [], "missing_words": missing},
                           found=False)

    async def _search_all(self, cols: list[tuple[str, str]], words: list[str], limit: int = 5) -> list[dict[str, Any]]:
        hits = []
        for t, c in cols:
            cond = sql.SQL(" AND ").join([sql.SQL("{c} ILIKE %s").format(c=sql.Identifier(c))] * len(words))
            q = sql.SQL("SELECT {c}, count(*) FROM {t} WHERE {w} GROUP BY {c} ORDER BY 2 DESC LIMIT %s").format(
                c=sql.Identifier(c), t=self._rel(t), w=cond)
            r = await self.ex.run(q, [*(f"%{w}%" for w in words), limit], max_rows=limit)
            if r.rows:
                hits.append({"table": t, "column": c, "matches": r.rows})
        return hits

    async def _initials(self, cols: list[tuple[str, str]], abbrev: str) -> list[dict[str, Any]]:
        hits = []
        for t, c in cols:
            q = sql.SQL("SELECT {c}, count(*) FROM {t} WHERE {c} LIKE '%% %%' GROUP BY {c}").format(c=sql.Identifier(c), t=self._rel(t))
            r = await self.ex.run(q, max_rows=MAX_DISTINCT_SCAN)
            if r.truncated:
                continue
            m = [[v, n] for v, n in r.rows if v and initials(str(v)) == abbrev]
            if m:
                hits.append({"table": t, "column": c, "matches": sorted(m, key=lambda x: -x[1])[:5]})
        return hits

    @staticmethod
    def _found(v: str, how: str, hits: list[dict[str, Any]], tried: list[str]) -> Observation:
        parts = [f"{h['table']}.{h['column']}: " + ", ".join(f"{m!r} ({n:,} rows)" for m, n in h["matches"]) for h in hits]
        return Observation(f"'{v}' found ({how} match) in " + "; ".join(parts),
                           {"value": v, "match": how, "hits": hits, "tried": tried}, found=True)
