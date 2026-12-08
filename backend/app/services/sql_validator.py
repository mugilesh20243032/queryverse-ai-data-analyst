"""SQL policy validator (AST-based, sqlglot). Runs before any generated SQL reaches the database.

Rules: one statement; a read query at the root; no write/DDL/COPY/SET/locking/SELECT INTO anywhere (CTEs and subqueries
included); only allowlisted tables in schema `retail`; no system catalogs; no denylisted functions; every column exists;
LIMIT injected or clamped. Defence in depth: the executor also uses a SELECT-only role in a read-only, time-boxed transaction.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError, SqlglotError
from sqlglot.optimizer.qualify import qualify

_FORBIDDEN_NAMES = ["Insert", "Update", "Delete", "Merge", "Drop", "Create", "Alter", "TruncateTable", "Command", "Copy", "Set",
                    "Grant", "Revoke", "Into", "Lock", "Transaction", "Commit", "Rollback", "Use", "Analyze", "Kill", "Pragma",
                    "Attach", "Detach", "LoadData", "Refresh", "Declare", "Execute", "Call"]
FORBIDDEN_NODES = tuple(getattr(exp, n) for n in _FORBIDDEN_NAMES if hasattr(exp, n))

DENIED_FUNCTIONS = {
    "pg_sleep", "pg_sleep_for", "pg_sleep_until", "pg_read_file", "pg_read_binary_file", "pg_ls_dir", "pg_stat_file",
    "lo_import", "lo_export", "lo_get", "lo_put", "dblink", "dblink_exec", "dblink_connect", "set_config", "pg_terminate_backend",
    "pg_cancel_backend", "pg_reload_conf", "pg_rotate_logfile", "query_to_xml", "table_to_xml", "pg_advisory_lock",
    "pg_advisory_xact_lock", "pg_notify", "txid_current", "pg_current_xact_id", "current_setting", "inet_server_addr",
    "pg_backend_pid", "version",
}
SYSTEM_SCHEMAS = {"pg_catalog", "information_schema", "pg_toast"}


@dataclass
class Issue:
    rule: str
    message: str
    hint: str = ""


@dataclass
class Validation:
    ok: bool
    sql: str | None = None                       # normalised, LIMIT-enforced SQL to execute
    issues: list[Issue] = field(default_factory=list)
    tables: list[str] = field(default_factory=list)
    limit_applied: int | None = None

    def feedback(self) -> str:
        """Short, safe text fed back to the model for a repair attempt."""
        return "\n".join(f"- {i.message}" + (f" Hint: {i.hint}" if i.hint else "") for i in self.issues)


def _fail(rule: str, message: str, hint: str = "") -> Validation:
    return Validation(ok=False, issues=[Issue(rule, message, hint)])


def _func_name(node: exp.Func) -> str:
    if isinstance(node, exp.Anonymous):
        return str(node.name).lower()
    try:
        return node.sql_name().lower()
    except Exception:  # pragma: no cover
        return type(node).__name__.lower()


def validate_sql(sql: str, schema: dict[str, dict[str, str]], *, max_rows: int = 500, allowed_schema: str = "retail") -> Validation:
    """`schema` maps table/view name -> {column: type} for the allowed schema only."""
    text = (sql or "").strip().rstrip(";").strip()
    if not text:
        return _fail("empty", "No SQL was produced.", "Return one SELECT statement.")
    try:
        statements = [s for s in sqlglot.parse(text, read="postgres") if s is not None]
    except ParseError as e:
        return _fail("parse_error", f"The SQL does not parse: {str(e).splitlines()[0][:200]}", "Return valid PostgreSQL.")
    if len(statements) != 1:
        return _fail("multiple_statements", f"{len(statements)} statements found; exactly one is allowed.",
                     "Return a single SELECT statement with no semicolons in between.")
    ast = statements[0]

    bad = sorted({type(n).__name__.upper() for n in ast.walk() if isinstance(n, FORBIDDEN_NODES)})
    if not isinstance(ast, exp.Query) or bad:
        found = ", ".join(bad) or type(ast).__name__.upper()
        return _fail("not_read_only", f"Only read-only SELECT queries are allowed (found {found}).", "Rewrite as a SELECT that only reads data.")

    for fn in ast.find_all(exp.Func):
        name = _func_name(fn)
        if name in DENIED_FUNCTIONS or name.startswith(("pg_", "lo_", "dblink")):
            return _fail("denied_function", f"Function {name}() is not allowed.", "Use standard SQL and aggregate functions only.")

    ctes = {c.alias_or_name.lower() for c in ast.find_all(exp.CTE)}
    used: set[str] = set()
    for t in ast.find_all(exp.Table):
        name, db = t.name.lower(), (t.db or "").lower()
        if not name:
            continue
        if db in SYSTEM_SCHEMAS or name.startswith("pg_"):
            return _fail("system_catalog", "System catalogs cannot be queried.", f"Query only the {allowed_schema} tables.")
        if not db and name in ctes:
            continue
        if db and db != allowed_schema:
            return _fail("schema_not_allowed", f"Schema '{db}' is not allowed.", f"Use only schema {allowed_schema}.")
        if name not in schema:
            return _fail("unknown_table", f"Table '{name}' does not exist in {allowed_schema}.",
                         f"Available: {', '.join(sorted(schema))}.")
        used.add(name)

    try:
        qualify(ast.copy(), schema={allowed_schema: schema}, dialect="postgres", db=allowed_schema,
                validate_qualify_columns=True, identify=False)
    except SqlglotError as e:
        msg = str(e).splitlines()[0][:200]
        cols = "; ".join(f"{t}({', '.join(c)})" for t, c in sorted(schema.items()) if not used or t in used)
        return _fail("unknown_column", f"Schema error: {msg}", f"Columns: {cols}")

    # qualify table references with the schema so search_path can never redirect them
    safe = ast.copy()
    for t in safe.find_all(exp.Table):
        if t.name and not t.db and t.name.lower() not in ctes:
            t.set("db", exp.to_identifier(allowed_schema))
    limit = safe.args.get("limit")
    applied = max_rows
    if limit is None:
        safe = safe.limit(max_rows)
    else:
        lim = limit.expression if isinstance(limit, exp.Limit) else None
        if isinstance(lim, exp.Literal) and lim.is_int:
            applied = min(int(lim.name), max_rows)
            if int(lim.name) > max_rows:
                limit.set("expression", exp.Literal.number(max_rows))
        else:
            safe = safe.limit(max_rows)   # non-literal LIMIT (expression/parameter): wrap with our own cap
    # comments are dropped from what runs: they can't change semantics, but could carry injected text into logs/prompts
    return Validation(ok=True, sql=safe.sql(dialect="postgres", comments=False), tables=sorted(used), limit_applied=applied)
