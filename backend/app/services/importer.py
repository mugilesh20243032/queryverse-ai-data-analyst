"""Import user data (CSV, Excel, SQLite) into a new PostgreSQL schema that the read-only role can query.

Runs synchronously (call it in a thread) with the app role, which owns the database and can create schemas. Everything for
one dataset happens in ONE transaction: a failure leaves nothing half-created.

* Names: table and column names are made SQL-safe (lower snake_case, <= 63 chars, unique, no leading digit). The original
  name is kept in a COMMENT, so the agent and the Data Browser can still show it.
* Types are inferred from the VALUES (SQLite's declared types are hints only: it stores anything anywhere): boolean,
  bigint, numeric, date, timestamp, otherwise text. Empty strings become NULL. BLOB columns are skipped.
* Keys: SQLite's declared primary/foreign keys are kept when the data satisfies them; for CSV/Excel a unique non-null `id` /
  `<table>_id` column becomes the primary key and `<other>_id` columns whose values all exist in that table become foreign
  keys. Keys are only ever added after checking the data, so they are real constraints.
"""
from __future__ import annotations

import csv
import io
import re
import sqlite3
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql

MAX_ROWS_PER_TABLE = 2_000_000
MAX_TABLES = 60
RESERVED = {"select", "from", "where", "table", "order", "group", "user", "limit", "offset", "join", "on", "as", "and", "or", "not",
            "null", "true", "false", "default", "check", "column", "constraint", "create", "primary", "foreign", "references", "union",
            "all", "any", "case", "when", "then", "else", "end", "desc", "asc", "in", "is", "like", "between", "distinct", "having", "to",
            "into", "grant", "analyse", "analyze", "both", "cast", "collate", "current_date", "current_time", "current_user", "do",
            "fetch", "for", "only", "placing", "returning", "session_user", "some", "symmetric", "trailing", "leading", "unique",
            "using", "variadic", "window", "with", "array", "asymmetric", "deferrable", "except", "initially", "intersect", "lateral",
            "localtime", "localtimestamp", "current_timestamp", "current_role", "current_catalog", "authorization", "binary", "freeze",
            "full", "ilike", "inner", "isnull", "left", "natural", "notnull", "outer", "overlaps", "right", "similar", "verbose", "cross"}

Progress = Callable[[str], None]


class ImportError_(Exception):
    """A problem with the uploaded data (shown to the user)."""


def sanitize(name: str, fallback: str = "col") -> str:
    """Deterministic SQL-safe name: 'Free Meal Count (K-12)' -> 'free_meal_count_k_12'."""
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(name).strip())
    s = re.sub(r"[^0-9a-zA-Z]+", "_", s).strip("_").lower()
    if not s:
        s = fallback
    if s[0].isdigit():
        s = f"{fallback}_{s}"
    if s in RESERVED:
        s = f"{s}_"
    return s[:63]


def unique_names(names: Iterable[str], fallback: str = "col") -> list[str]:
    out: list[str] = []
    for n in names:
        base = sanitize(n, fallback)
        cand, i = base, 2
        while cand in out:
            suffix = f"_{i}"
            cand = base[: 63 - len(suffix)] + suffix
            i += 1
        out.append(cand)
    return out


def schema_id(title: str) -> str:
    return ("u_" + sanitize(title, "data"))[:40].rstrip("_")


# ---------------------------------------------------------------- type inference
_INT = re.compile(r"^[+-]?\d{1,18}$")
_NUM = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TS = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2}(\.\d+)?)?$")
_BOOL = {"true": True, "false": False, "t": True, "f": False, "yes": True, "no": False}
ORDER = ["boolean", "bigint", "numeric", "date", "timestamp", "text"]


def _kind(v: str) -> str:
    lv = v.lower()
    if lv in _BOOL:
        return "boolean"
    if _INT.match(v):
        return "bigint"
    if _NUM.match(v) and lv not in ("nan", "inf", "infinity"):
        return "numeric"
    if _DATE.match(v):
        try:
            date.fromisoformat(v)
            return "date"
        except ValueError:
            return "text"
    if _TS.match(v):
        try:
            datetime.fromisoformat(v.replace(" ", "T"))
            return "timestamp"
        except ValueError:
            return "text"
    return "text"


def merge(a: str | None, b: str) -> str:
    if a is None or a == b:
        return b
    pair = {a, b}
    if pair <= {"bigint", "numeric"}:
        return "numeric"
    if pair <= {"date", "timestamp"}:
        return "timestamp"
    return "text"


def to_text(v: Any) -> str | None:
    """Normalise one cell to text (None for empty). Excel/SQLite give typed values; CSV gives strings."""
    if v is None:
        return None
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        if v != v:   # NaN
            return None
        return repr(int(v)) if v.is_integer() and abs(v) < 1e15 else repr(v)
    if isinstance(v, datetime):
        return v.isoformat(sep=" ")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, (bytes, memoryview)):
        return None
    s = str(v).strip()
    return s or None


@dataclass
class TableData:
    name: str                          # sanitized
    original: str
    columns: list[str]                 # sanitized
    originals: list[str]
    rows: list[list[str | None]]
    declared_pk: list[str] = field(default_factory=list)                  # sanitized column names
    declared_fks: list[tuple[str, str, str]] = field(default_factory=list)  # (column, ref_table_original, ref_column_original)
    types: list[str] = field(default_factory=list)
    comments: dict[str, str] = field(default_factory=dict)              # original column -> description


def infer(t: TableData) -> None:
    kinds: list[str | None] = [None] * len(t.columns)
    for r in t.rows:
        for i, v in enumerate(r):
            if v is not None and kinds[i] != "text":
                kinds[i] = merge(kinds[i], _kind(v))
    t.types = [k or "text" for k in kinds]


# ---------------------------------------------------------------- readers
def read_csv(path: Path, original_name: str) -> TableData:
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig", errors="replace")
    try:
        dialect = csv.Sniffer().sniff(text[:20000], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    header = next(reader, None)
    if not header or not any(h.strip() for h in header):
        raise ImportError_(f"{original_name}: the first row must be a header with column names.")
    rows = []
    for r in reader:
        if not any(c.strip() for c in r):
            continue
        r = (r + [""] * len(header))[: len(header)]
        rows.append([to_text(c) for c in r])
        if len(rows) > MAX_ROWS_PER_TABLE:
            raise ImportError_(f"{original_name}: more than {MAX_ROWS_PER_TABLE:,} rows.")
    stem = Path(original_name).stem
    return TableData(sanitize(stem, "table"), stem, unique_names(header), [h.strip() for h in header], rows)


def read_excel(path: Path, original_name: str) -> list[TableData]:
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    out = []
    for ws in wb.worksheets:
        it = ws.iter_rows(values_only=True)
        header = next(it, None)
        if not header or not any(h not in (None, "") for h in header):
            continue
        hdr = [str(h) if h not in (None, "") else f"column_{i + 1}" for i, h in enumerate(header)]
        rows = []
        for r in it:
            vals = [to_text(v) for v in list(r)[: len(hdr)]]
            vals += [None] * (len(hdr) - len(vals))
            if any(v is not None for v in vals):
                rows.append(vals)
            if len(rows) > MAX_ROWS_PER_TABLE:
                raise ImportError_(f"{original_name} / {ws.title}: more than {MAX_ROWS_PER_TABLE:,} rows.")
        name = ws.title if len(wb.worksheets) > 1 else Path(original_name).stem
        out.append(TableData(sanitize(name, "table"), name, unique_names(hdr), hdr, rows))
    if not out:
        raise ImportError_(f"{original_name}: no sheet with a header row.")
    return out


def read_sqlite(path: Path) -> list[TableData]:
    # read-only, and don't run anything stored in the file (triggers/views are never executed by reading tables)
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        conn.execute("PRAGMA trusted_schema = OFF")
        names = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    except sqlite3.DatabaseError as e:
        raise ImportError_("That file isn't a readable SQLite database.") from e
    out = []
    for tname in names[:MAX_TABLES]:
        q = tname.replace('"', '""')
        info = conn.execute(f'PRAGMA table_info("{q}")').fetchall()      # cid, name, type, notnull, default, pk
        keep = [c for c in info if "BLOB" not in (c[2] or "").upper()]
        if not keep:
            continue
        originals = [c[1] for c in keep]
        cols = unique_names(originals)
        sel = ", ".join('"' + c.replace('"', '""') + '"' for c in originals)
        rows = []
        for r in conn.execute(f'SELECT {sel} FROM "{q}"'):
            rows.append([to_text(v) for v in r])
            if len(rows) > MAX_ROWS_PER_TABLE:
                raise ImportError_(f"table {tname}: more than {MAX_ROWS_PER_TABLE:,} rows.")
        pk = [cols[originals.index(c[1])] for c in sorted((c for c in keep if c[5]), key=lambda c: c[5])]
        fks = [(cols[originals.index(f[3])], f[2], f[4]) for f in conn.execute(f'PRAGMA foreign_key_list("{q}")')
               if f[3] in originals and f[4]]
        out.append(TableData(sanitize(tname, "table"), tname, cols, originals, rows, pk, fks))
    conn.close()
    if not out:
        raise ImportError_("The SQLite database has no tables.")
    return out


def read_files(files: list[tuple[str, Path]]) -> tuple[list[TableData], str]:
    tables: list[TableData] = []
    kinds = set()
    for original, path in files:
        ext = Path(original).suffix.lower()
        if ext in (".csv", ".tsv", ".txt"):
            tables.append(read_csv(path, original))
            kinds.add("csv")
        elif ext in (".xlsx", ".xlsm"):
            tables.extend(read_excel(path, original))
            kinds.add("excel")
        elif ext in (".sqlite", ".sqlite3", ".db"):
            with open(path, "rb") as f:
                if f.read(16) != b"SQLite format 3\x00":
                    raise ImportError_(f"{original} isn't a SQLite database.")
            tables.extend(read_sqlite(path))
            kinds.add("sqlite")
        else:
            raise ImportError_(f"{original}: unsupported file type (use .csv, .tsv, .xlsx, .sqlite or .db).")
    if not tables:
        raise ImportError_("No tables found in the uploaded files.")
    if len(tables) > MAX_TABLES:
        raise ImportError_(f"Too many tables ({len(tables)}); the limit is {MAX_TABLES}.")
    names = unique_names([t.name for t in tables], "table")
    for t, n in zip(tables, names, strict=True):
        t.name = n
    return tables, "+".join(sorted(kinds))


# ---------------------------------------------------------------- writer
def _copy_rows(cur: psycopg.Cursor, schema: str, t: TableData) -> None:
    stmt = sql.SQL("COPY {}.{} ({}) FROM STDIN").format(sql.Identifier(schema), sql.Identifier(t.name),
                                                       sql.SQL(", ").join(sql.Identifier(c) for c in t.columns))
    with cur.copy(stmt) as cp:
        for r in t.rows:
            cp.write_row(r)


def _try(conn: psycopg.Connection, stmt: sql.Composed, params: list | None = None) -> bool:
    """Run one DDL statement in a savepoint; False (and nothing changed) if the data doesn't satisfy it."""
    try:
        with conn.transaction():
            conn.execute(stmt, params)
        return True
    except psycopg.Error:
        return False


def write(dsn: str, schema: str, tables: list[TableData], *, ro_role: str, description: str = "", progress: Progress | None = None,
          table_comments: dict[str, str] | None = None, column_comments: dict[tuple[str, str], str] | None = None) -> dict[str, Any]:
    """Create `schema` with the tables, keys, comments and read-only grants. Returns a summary."""
    say = progress or (lambda _m: None)
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", schema):
        raise ImportError_("invalid dataset id")
    for t in tables:
        infer(t)
    by_original = {t.original.lower(): t for t in tables}
    ident = sql.Identifier(schema)
    summary: dict[str, Any] = {"tables": {}, "primary_keys": {}, "foreign_keys": []}
    with psycopg.connect(dsn) as conn:
        with conn.transaction():
            conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(ident))
            conn.execute(sql.SQL("CREATE SCHEMA {}").format(ident))
            with conn.cursor() as cur:
                for i, t in enumerate(tables, 1):
                    say(f"Creating table {t.name} ({i}/{len(tables)}, {len(t.rows):,} rows)")
                    cols = sql.SQL(", ").join(sql.SQL("{} {}").format(sql.Identifier(c), sql.SQL(ty))
                                              for c, ty in zip(t.columns, t.types, strict=True))
                    cur.execute(sql.SQL("CREATE TABLE {}.{} ({})").format(ident, sql.Identifier(t.name), cols))
                    _copy_rows(cur, schema, t)
                    summary["tables"][t.name] = len(t.rows)
            say("Adding keys")
            for t in tables:
                rel = sql.SQL("{}.{}").format(ident, sql.Identifier(t.name))
                pk = t.declared_pk or [c for c in t.columns if c in ("id", f"{t.name}_id", f"{t.name.rstrip('s')}_id")][:1]
                if pk and _try(conn, sql.SQL("ALTER TABLE {} ADD PRIMARY KEY ({})").format(rel, sql.SQL(", ").join(map(sql.Identifier, pk)))):
                    summary["primary_keys"][t.name] = pk
            for t in tables:   # declared FKs (SQLite), then naming-convention FKs (CSV/Excel), each verified against the data
                cands = []
                for col, ref_table, ref_col in t.declared_fks:
                    target = by_original.get(ref_table.lower())
                    if target and ref_col in target.originals:
                        cands.append((col, target, target.columns[target.originals.index(ref_col)]))
                if not t.declared_fks:
                    for col in t.columns:
                        for target in tables:
                            tpk = summary["primary_keys"].get(target.name)
                            if target is not t and tpk == [col]:
                                cands.append((col, target, col))
                for col, target, tcol in cands:
                    if summary["primary_keys"].get(target.name) != [tcol]:
                        continue
                    name = sql.Identifier(f"{t.name}_{col}_fkey"[:63])
                    stmt = sql.SQL("ALTER TABLE {}.{} ADD CONSTRAINT {} FOREIGN KEY ({}) REFERENCES {}.{} ({})").format(
                        ident, sql.Identifier(t.name), name, sql.Identifier(col), ident, sql.Identifier(target.name), sql.Identifier(tcol))
                    if _try(conn, stmt):
                        summary["foreign_keys"].append(f"{t.name}.{col} -> {target.name}.{tcol}")
            say("Adding descriptions and read-only access")
            if description:
                conn.execute(sql.SQL("COMMENT ON SCHEMA {} IS {}").format(ident, sql.Literal(description[:1000])))
            for t in tables:
                rel = sql.SQL("{}.{}").format(ident, sql.Identifier(t.name))
                tc = (table_comments or {}).get(t.original) or (f"Imported from '{t.original}'." if t.original != t.name else "")
                if tc:
                    conn.execute(sql.SQL("COMMENT ON TABLE {} IS {}").format(rel, sql.Literal(tc[:1000])))
                for c, orig in zip(t.columns, t.originals, strict=True):
                    parts = []
                    if orig != c:
                        parts.append(f"Original name: {orig}.")
                    extra = (column_comments or {}).get((t.original.lower(), orig.lower()))
                    if extra:
                        parts.append(extra)
                    if parts:
                        conn.execute(sql.SQL("COMMENT ON COLUMN {}.{} IS {}").format(rel, sql.Identifier(c), sql.Literal(" ".join(parts)[:1000])))
            ro = sql.Identifier(ro_role)
            conn.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(ident, ro))
            conn.execute(sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA {} TO {}").format(ident, ro))
        conn.autocommit = True
        for t in tables:
            conn.execute(sql.SQL("ANALYZE {}.{}").format(ident, sql.Identifier(t.name)))
    say("Done")
    return summary


def drop(dsn: str, schema: str) -> None:
    if not re.fullmatch(r"u_[a-z0-9_]{1,38}", schema):
        raise ImportError_("only uploaded datasets can be deleted")
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))

