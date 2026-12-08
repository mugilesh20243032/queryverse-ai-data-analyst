"""Executes validated SQL as the SELECT-only `analyst_ro` role, inside a read-only transaction with its own timeout.

Errors returned to callers (and to the model for repair) contain only the database's primary message, never
connection strings, hosts, roles or stack traces.
"""
from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import psycopg
from psycopg.sql import Composable
from psycopg_pool import AsyncConnectionPool

from ..shared.errors import AppError


class QueryError(AppError):
    def __init__(self, code: str, message: str):
        super().__init__(code, message, 400)


@dataclass
class QueryResult:
    columns: list[str]
    types: list[str]
    rows: list[list[Any]]
    row_count: int
    truncated: bool
    duration_ms: int


def _jsonable(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, (bytes, memoryview)):
        return "<binary>"
    return v


_TYPE = {16: "bool", 20: "int", 21: "int", 23: "int", 700: "float", 701: "float", 1700: "numeric", 25: "text", 1043: "text",
         1082: "date", 1114: "timestamp", 1184: "timestamp"}


class QueryExecutor:
    def __init__(self, pool: AsyncConnectionPool, timeout_ms: int = 5000, max_rows: int = 500):
        self.pool, self.timeout_ms, self.max_rows = pool, timeout_ms, max_rows

    async def run(self, sql: str | Composable, params: Sequence[Any] | None = None, *, max_rows: int | None = None) -> QueryResult:
        """`sql` is validated model SQL, or a query composed by the inspection tools from whitelisted identifiers
        (values always go in `params`, never into the SQL text)."""
        cap = self.max_rows if max_rows is None else max_rows
        t0 = time.perf_counter()
        cols: list[str] = []
        types: list[str] = []
        rows: list[Any] = []
        try:
            async with self.pool.connection() as conn:
                async with conn.transaction() as tx:
                    async with conn.cursor() as cur:
                        # belt and braces: the role is already read-only and time-boxed, but set both per transaction
                        await cur.execute("SET TRANSACTION READ ONLY")
                        await cur.execute(f"SET LOCAL statement_timeout = {int(self.timeout_ms)}")
                        await cur.execute(sql, params)  # type: ignore[arg-type]  # str or psycopg Composed
                        cols = [d.name for d in cur.description or []]
                        types = [_TYPE.get(d.type_code, "text") for d in cur.description or []]
                        rows = await cur.fetchmany(cap + 1)
                    raise psycopg.Rollback(tx)   # never commit anything from this connection (exits the block cleanly)
        except psycopg.errors.QueryCanceled as e:
            raise QueryError("query_timeout", f"The query took longer than {self.timeout_ms // 1000} s and was cancelled.") from e
        except psycopg.errors.InsufficientPrivilege as e:
            raise QueryError("permission_denied", "The query tried to access data it is not allowed to read.") from e
        except psycopg.errors.ReadOnlySqlTransaction as e:
            raise QueryError("read_only", "The query tried to modify data; only reads are allowed.") from e
        except psycopg.Error as e:
            primary = getattr(getattr(e, "diag", None), "message_primary", None) or "The database rejected the query."
            raise QueryError("query_error", f"Database error: {primary[:300]}") from e
        truncated = len(rows) > cap
        rows = rows[:cap]
        return QueryResult(cols, types, [[_jsonable(v) for v in r] for r in rows], len(rows), truncated,
                           int((time.perf_counter() - t0) * 1000))
