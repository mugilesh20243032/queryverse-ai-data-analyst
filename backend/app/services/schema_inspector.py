"""Reads the allowed schema (tables, views, columns, types, comments, keys, relationships) from the live database.

Keys come from pg_catalog, not information_schema: information_schema only shows constraints on tables the current role
OWNS, so the SELECT-only role used here would see no primary or foreign keys at all."""
from __future__ import annotations

from dataclasses import dataclass, field

from psycopg_pool import AsyncConnectionPool

TABLES_SQL = """
SELECT c.relname, CASE c.relkind WHEN 'v' THEN 'view' ELSE 'table' END, obj_description(c.oid, 'pg_class'),
       GREATEST(COALESCE(s.n_live_tup, 0), c.reltuples::bigint, 0)
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
LEFT JOIN pg_stat_user_tables s ON s.relid = c.oid
WHERE n.nspname = %s AND c.relkind IN ('r', 'v', 'p') AND NOT c.relispartition ORDER BY 1
"""
COLUMNS_SQL = """
SELECT c.table_name, c.column_name, c.data_type, c.is_nullable = 'YES',
       col_description(format('%%I.%%I', c.table_schema, c.table_name)::regclass, c.ordinal_position)
FROM information_schema.columns c WHERE c.table_schema = %s ORDER BY c.table_name, c.ordinal_position
"""
PKS_SQL = """
SELECT c.relname, a.attname
FROM pg_constraint k
JOIN pg_class c ON c.oid = k.conrelid JOIN pg_namespace n ON n.oid = c.relnamespace
JOIN LATERAL unnest(k.conkey) WITH ORDINALITY AS u(attnum, ord) ON true
JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = u.attnum
WHERE n.nspname = %s AND k.contype = 'p' ORDER BY c.relname, u.ord
"""
FKS_SQL = """
SELECT c.relname, a.attname, rc.relname, ra.attname
FROM pg_constraint k
JOIN pg_class c ON c.oid = k.conrelid JOIN pg_namespace n ON n.oid = c.relnamespace
JOIN pg_class rc ON rc.oid = k.confrelid
JOIN LATERAL unnest(k.conkey, k.confkey) AS u(a1, a2) ON true
JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = u.a1
JOIN pg_attribute ra ON ra.attrelid = rc.oid AND ra.attnum = u.a2
WHERE n.nspname = %s AND k.contype = 'f' ORDER BY c.relname, a.attname
"""


@dataclass
class Column:
    name: str
    type: str
    nullable: bool
    description: str | None = None


@dataclass
class Table:
    name: str
    kind: str
    description: str | None
    approx_rows: int
    columns: list[Column] = field(default_factory=list)
    references: list[str] = field(default_factory=list)   # "col -> table.col"
    primary_key: list[str] = field(default_factory=list)


@dataclass
class Catalog:
    schema: str
    tables: dict[str, Table]

    def column_map(self) -> dict[str, dict[str, str]]:
        return {t: {c.name: c.type for c in tbl.columns} for t, tbl in self.tables.items()}

    def links(self) -> dict[str, dict[str, list[tuple[str, str, bool]]]]:
        """Undirected foreign-key graph: links[a][b] = [(col in a, col in b, a_is_child), ...]. a_is_child is True when a
        references b (many a rows per b row). Composite keys keep all their column pairs."""
        g: dict[str, dict[str, list[tuple[str, str, bool]]]] = {}
        for t, tbl in self.tables.items():
            for ref in tbl.references:
                col, target = (x.strip() for x in ref.split("->"))
                rt, rcol = target.rsplit(".", 1)
                if rt not in self.tables or rt == t:
                    continue
                g.setdefault(t, {}).setdefault(rt, []).append((col, rcol, True))
                g.setdefault(rt, {}).setdefault(t, []).append((rcol, col, False))
        return g

    def fan_out(self, path: list[str]) -> str | None:
        """The shared parent if the path goes up to a parent and back down to another child (child -> parent <- child):
        such a join pairs every row of one side with every row of the other that shares the parent. Not a real link."""
        g = self.links()
        went_up = None
        for x, y in zip(path, path[1:], strict=False):
            up = g[x][y][0][2]
            if up:
                went_up = y
            elif went_up:
                return went_up
        return None

    def join_path(self, a: str, b: str, max_hops: int = 4) -> list[str] | None:
        """Shortest chain of tables from a to b along foreign keys (breadth first), or None."""
        if a == b or a not in self.tables or b not in self.tables:
            return None
        g = self.links()
        prev: dict[str, str] = {a: a}
        frontier = [a]
        for _ in range(max_hops):
            nxt = []
            for t in frontier:
                for u in sorted(g.get(t, {})):
                    if u not in prev:
                        prev[u] = t
                        nxt.append(u)
            if b in prev:
                path = [b]
                while path[-1] != a:
                    path.append(prev[path[-1]])
                return path[::-1]
            frontier = nxt
        return None

    def join_sql(self, path: list[str]) -> str:
        """'a JOIN b ON a.x = b.x JOIN c ON ...' for a path from join_path."""
        g = self.links()
        out = path[0]
        for x, y in zip(path, path[1:], strict=False):
            cond = " AND ".join(f"{x}.{cx} = {y}.{cy}" for cx, cy, _ in g[x][y])
            out += f" JOIN {y} ON {cond}"
        return out

    def describe(self, only: list[str] | None = None) -> str:
        """Compact schema description for prompts."""
        out = []
        for name, t in self.tables.items():
            if only and name not in only:
                continue
            cols = ", ".join(f"{c.name} {c.type}" + (f" -- {c.description}" if c.description else "") for c in t.columns)
            refs = f"\n  references: {'; '.join(t.references)}" if t.references else ""
            out.append(f"{self.schema}.{name} ({t.kind}): {t.description or ''}\n  columns: {cols}{refs}")
        return "\n".join(out)


async def inspect(pool: AsyncConnectionPool, schema: str = "retail") -> Catalog:
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(TABLES_SQL, (schema,))
        tables = {r[0]: Table(r[0], r[1], r[2], int(r[3])) for r in await cur.fetchall()}
        await cur.execute(COLUMNS_SQL, (schema,))
        for t, col, typ, nullable, desc in await cur.fetchall():
            if t in tables:
                tables[t].columns.append(Column(col, typ, nullable, desc))
        await cur.execute(PKS_SQL, (schema,))
        for t, col in await cur.fetchall():
            if t in tables:
                tables[t].primary_key.append(col)
        await cur.execute(FKS_SQL, (schema,))
        for t, col, rt, rcol in await cur.fetchall():
            if t in tables:
                tables[t].references.append(f"{col} -> {rt}.{rcol}")
    return Catalog(schema, tables)
