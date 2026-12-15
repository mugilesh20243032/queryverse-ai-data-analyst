"""What a query MEANS, worked out from its syntax tree (no model): which joins are real relationships, and a plain
description of what it returns.

Seen live (bird_formula_1): "top three champions" joined `drivers.driver_id = constructors.constructor_id`. Every check
passed (valid, read-only, 3 rows) and the answer showed team names for three drivers. A driver id compared with a team id
is not a relationship; the foreign keys say so. A description written by the same model would have said "names of the
top drivers" (what it meant), so the description is built here from what the SQL does.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import sqlglot
from sqlglot import exp

from .schema_inspector import Catalog


@dataclass
class BadJoin:
    left: str            # "drivers.driver_id"
    right: str           # "constructors.constructor_id"
    left_entity: str     # what the left column identifies (a table name)
    right_entity: str
    path: list[str] | None   # the real chain of tables between the two entities, if any
    via: list[str] | None = None   # every table that references both (the usual way to connect them)

    def message(self) -> str:
        return (f"The join {self.left} = {self.right} compares an id from {self.left_entity} with an id from {self.right_entity}: "
                "they identify different things, so the rows it pairs are unrelated.")

    def hint(self) -> str:
        if self.via:
            return (f"{self.left_entity} and {self.right_entity} are connected through {' or '.join(self.via)} (it references both): "
                    "join through the one that fits the question.")
        if self.path and len(self.path) > 2:
            via = " -> ".join(self.path)
            return f"{self.left_entity} and {self.right_entity} are connected through {via}: join along those references."
        if self.path:
            return f"Join {self.left_entity} and {self.right_entity} on their declared reference instead."
        return f"The data has no relationship between {self.left_entity} and {self.right_entity}; don't join them."


def _parse(sql: str) -> exp.Expression | None:
    try:
        tree = sqlglot.parse_one(sql, read="postgres")
    except Exception:   # noqa: BLE001 - meaning checks are best effort; the validator reports parse errors
        return None
    return tree if isinstance(tree, exp.Expression) else None


def _scope_aliases(sel: exp.Select, catalog: Catalog) -> dict[str, str]:
    """alias (or bare name) -> catalog table for the tables this SELECT reads directly (CTEs and subqueries excluded)."""
    out: dict[str, str] = {}
    for t in sel.find_all(exp.Table):
        if t.find_ancestor(exp.Select) is not sel:
            continue
        name = t.name.lower()
        if name in catalog.tables:
            out[(t.alias or name).lower()] = name
            out.setdefault(name, name)
    return out


def entity_of(catalog: Catalog, table: str, column: str) -> str | None:
    """The table whose rows this column identifies: the referenced table for a foreign key, the table itself for its own
    single-column primary key, else None (an ordinary column, or a part of a composite key)."""
    tbl = catalog.tables.get(table)
    if tbl is None:
        return None
    col = column.lower()
    for ref in tbl.references:
        src, target = (x.strip() for x in ref.split("->"))
        if src.lower() == col:
            return target.rsplit(".", 1)[0].lower()
    if [c.lower() for c in tbl.primary_key] == [col]:
        return table
    return None


def bad_joins(sql: str, catalog: Catalog) -> list[BadJoin]:
    """Equality joins between two columns that identify DIFFERENT things (by the declared keys). Quiet when the dataset
    declares no keys, or a column's meaning isn't known from them: only a certain mismatch is reported."""
    tree = _parse(sql)
    if tree is None or not catalog.links():
        return []
    out: list[BadJoin] = []
    seen: set[tuple[str, str]] = set()
    for sel in tree.find_all(exp.Select):
        alias = _scope_aliases(sel, catalog)
        conds: list[exp.Expression] = [j.args["on"] for j in sel.args.get("joins") or [] if j.args.get("on")]
        if sel.args.get("where"):
            conds.append(sel.args["where"].this)    # old-style joins: FROM a, b WHERE a.x = b.y
        for cond in conds:
            for eq in cond.find_all(exp.EQ):
                a, b = eq.left, eq.right
                if not (isinstance(a, exp.Column) and isinstance(b, exp.Column) and a.table and b.table):
                    continue
                ta, tb = alias.get(a.table.lower()), alias.get(b.table.lower())
                if not ta or not tb or ta == tb:
                    continue
                ea, eb = entity_of(catalog, ta, a.name), entity_of(catalog, tb, b.name)
                if ea is None or eb is None or ea == eb:
                    continue
                key = (f"{ta}.{a.name.lower()}", f"{tb}.{b.name.lower()}")
                if key in seen:
                    continue
                seen.add(key)
                g = catalog.links()
                via = sorted(t for t in g.get(ea, {}) if t in g.get(eb, {}) and t not in (ea, eb))[:4]
                out.append(BadJoin(key[0], key[1], ea, eb, catalog.join_path(ea, eb), via or None))
    return out


# ------------------------------------------------------------------ description
def _resolve(e: exp.Expression, alias: dict[str, str]) -> str:
    """The expression as SQL with table aliases replaced by the real table names (T2.name -> constructors.name)."""
    e = e.copy()
    for c in e.find_all(exp.Column):
        if c.table and c.table.lower() in alias:
            c.set("table", exp.to_identifier(alias[c.table.lower()]))
    return e.sql(dialect="postgres")


def _column_note(e: exp.Expression, alias: dict[str, str], catalog: Catalog) -> str:
    """The catalog description of a plain column (shortened), when it has one."""
    if not isinstance(e, exp.Column):
        return ""
    t = alias.get(e.table.lower()) if e.table else None
    if t is None:
        owners = [n for n in dict.fromkeys(alias.values()) if any(c.name == e.name for c in catalog.tables[n].columns)]
        t = owners[0] if len(owners) == 1 else None
    if t is None:
        return ""
    col = next((c for c in catalog.tables[t].columns if c.name == e.name), None)
    desc = " ".join((col.description or "").split()) if col else ""
    return f" ({desc[:90]})" if desc else ""


def _describe_select(sel: exp.Select, catalog: Catalog, joins_flagged: set[tuple[str, str]], indent: str = "") -> list[str]:
    alias = _scope_aliases(sel, catalog)
    lines: list[str] = []
    cols = []
    for e in sel.expressions:
        inner = e.this if isinstance(e, exp.Alias) else e
        text = _resolve(inner, alias)
        name = e.alias if isinstance(e, exp.Alias) else ""
        cols.append(f"{text}{f' AS {name}' if name and name != text else ''}{_column_note(inner, alias, catalog)}")
    lines.append(f"{indent}Returns: " + "; ".join(cols))
    src = sel.args.get("from") or sel.args.get("from_")
    if src is not None:
        lines.append(f"{indent}From: {_resolve(src.this, alias)}")
    for j in sel.args.get("joins") or []:
        on = j.args.get("on")
        target = _resolve(j.this, alias)
        text = f"{indent}Joins {target}" + (f" on {_resolve(on, alias)}" if on is not None else "")
        if on is not None:
            for eq in on.find_all(exp.EQ):
                if isinstance(eq.left, exp.Column) and isinstance(eq.right, exp.Column) and eq.left.table and eq.right.table:
                    pair = (f"{alias.get(eq.left.table.lower(), '')}.{eq.left.name.lower()}",
                            f"{alias.get(eq.right.table.lower(), '')}.{eq.right.name.lower()}")
                    if pair in joins_flagged or pair[::-1] in joins_flagged:
                        text += "  [NOT A REAL RELATIONSHIP: these columns identify different things]"
        lines.append(text)
    if sel.args.get("where") is not None:
        lines.append(f"{indent}Keeps only rows where: {_resolve(sel.args['where'].this, alias)}")
    if sel.args.get("group") is not None:
        lines.append(f"{indent}One row per: " + ", ".join(_resolve(g, alias) for g in sel.args["group"].expressions))
    if sel.args.get("having") is not None:
        lines.append(f"{indent}Keeps only groups where: {_resolve(sel.args['having'].this, alias)}")
    if sel.args.get("distinct") is not None:
        lines.append(f"{indent}Removes duplicate rows")
    if sel.args.get("order") is not None:
        lines.append(f"{indent}Sorted by: " + ", ".join(_resolve(o, alias) for o in sel.args["order"].expressions))
    if sel.args.get("limit") is not None:
        lines.append(f"{indent}Keeps the first {sel.args['limit'].expression.sql()} rows")
    return lines


def describe_sql(sql: str, catalog: Catalog, max_rows: int | None = None) -> str:
    """A plain, faithful account of what the query returns, built from its syntax tree. Empty if it doesn't parse.
    `max_rows`: the LIMIT the validator adds to every query (not part of what the user asked) is left out."""
    tree = _parse(sql)
    if not isinstance(tree, exp.Query):
        return ""
    flagged = {(b.left, b.right) for b in bad_joins(sql, catalog)}
    lines: list[str] = []
    for cte in tree.find_all(exp.CTE):
        if isinstance(cte.this, exp.Select):
            lines.append(f"Step \"{cte.alias_or_name}\":")
            lines += _describe_select(cte.this, catalog, flagged, "  ")
    main = tree if isinstance(tree, exp.Select) else None
    if main is None:
        return "\n".join(lines + [f"Then: {tree.sql(dialect='postgres')}"])
    if lines:
        lines.append("Final result:")
    out = _describe_select(main, catalog, flagged, "  " if lines else "")
    if max_rows is not None:
        out = [x for x in out if x.strip() != f"Keeps the first {max_rows} rows"]
    return "\n".join(lines + out)


def is_trivial(sql: str) -> bool:
    """One table, no join, filter, grouping or aggregate: nothing in it can mean something other than it says."""
    tree = _parse(sql)
    if tree is None or not isinstance(tree, exp.Select):
        return False
    if any(tree.find_all(exp.Join, exp.CTE, exp.Subquery, exp.AggFunc, exp.Window)):
        return False
    return not any(tree.args.get(k) is not None for k in ("where", "group", "having"))


def same_query(a: str | None, b: str | None) -> bool:
    """Equal after normalising formatting, case and the row cap (the validator adds LIMIT)."""
    if not a or not b:
        return False

    def norm(s: str) -> Any:
        t = _parse(s)
        if t is None:
            return " ".join(s.lower().split())
        t = t.copy()
        if isinstance(t, exp.Select) and t.args.get("limit") is not None:
            t.set("limit", None)
        for tbl in t.find_all(exp.Table):     # the stored SQL is schema-qualified; the model's often isn't
            tbl.set("db", None)
        return t.sql(dialect="postgres", normalize=True, pretty=False).lower()

    return bool(norm(a) == norm(b))
