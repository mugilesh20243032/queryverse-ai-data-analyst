"""The safety boundary: validator rules, plus proof that the execution role itself cannot modify or over-read data."""
import pytest
from psycopg_pool import AsyncConnectionPool

from app.services.charts import choose_chart
from app.services.query_executor import QueryError, QueryExecutor
from app.services.sql_validator import validate_sql

from .conftest import RO_DB

SCHEMA = {"sales": {"country": "text", "line_total": "numeric", "invoice_date": "timestamp", "customer_id": "integer",
                    "description": "text", "quantity": "integer"},
          "invoices": {"invoice_no": "text", "invoice_date": "timestamp", "customer_id": "integer", "is_cancellation": "boolean"}}


@pytest.mark.parametrize("sql,rule", [
    ("SELECT 1; DROP TABLE retail.sales", "multiple_statements"),
    ("DELETE FROM retail.invoices", "not_read_only"),
    ("WITH x AS (DELETE FROM retail.invoices RETURNING *) SELECT * FROM x", "not_read_only"),
    ("SELECT * INTO retail.copy FROM retail.sales", "not_read_only"),
    ("UPDATE retail.invoices SET customer_id = 1", "not_read_only"),
    ("DrOp TaBlE retail.sales", "not_read_only"),
    ("COPY retail.sales TO '/tmp/x'", "not_read_only"),
    ("SET statement_timeout = 0", "not_read_only"),
    ("SELECT * FROM retail.invoices FOR UPDATE", "not_read_only"),
    ("SELECT pg_sleep(10)", "denied_function"),
    ("SELECT pg_read_file('/etc/passwd')", "denied_function"),
    ("SELECT current_setting('server_version')", "denied_function"),
    ("SELECT * FROM information_schema.tables", "system_catalog"),
    ("SELECT * FROM pg_catalog.pg_roles", "system_catalog"),
    ("SELECT usename FROM pg_user", "system_catalog"),
    ("SELECT * FROM public.analyses", "schema_not_allowed"),          # the app's own tables are off-limits
    ("SELECT * FROM retail.secrets", "unknown_table"),
    ("SELECT revenue FROM retail.sales", "unknown_column"),
    ("SELEC country FROM retail.sales", "parse_error"),
    ("", "empty"),
])
def test_validator_blocks(sql, rule):
    v = validate_sql(sql, SCHEMA)
    assert not v.ok and v.issues[0].rule == rule, (sql, v.issues)


def test_comment_cannot_hide_a_second_statement():
    v = validate_sql("SELECT country FROM sales -- ; DROP TABLE sales", SCHEMA)
    assert v.ok and "DROP" not in v.sql.upper()
    v = validate_sql("SELECT country FROM sales /* ok */; DROP TABLE sales", SCHEMA)
    assert not v.ok and v.issues[0].rule == "multiple_statements"


def test_valid_queries_are_qualified_and_limited():
    v = validate_sql("WITH t AS (SELECT country, SUM(line_total) s FROM sales GROUP BY country) SELECT * FROM t ORDER BY s DESC", SCHEMA)
    assert v.ok and "retail.sales" in v.sql and v.sql.endswith("LIMIT 500") and v.tables == ["sales"]
    assert validate_sql("SELECT country FROM sales LIMIT 10", SCHEMA).sql.endswith("LIMIT 10")
    clamped = validate_sql("SELECT country FROM sales LIMIT 100000", SCHEMA, max_rows=200)
    assert clamped.ok and clamped.sql.endswith("LIMIT 200") and clamped.limit_applied == 200


def test_repair_feedback_lists_columns_without_leaking_anything_else():
    v = validate_sql("SELECT revenue FROM sales", SCHEMA)
    fb = v.feedback()
    assert "Columns: sales(country, line_total" in fb and "invoices(" not in fb


async def _executor(timeout_ms=2000):
    pool = AsyncConnectionPool(RO_DB, min_size=1, max_size=2, open=False)
    await pool.open(wait=True)
    return pool, QueryExecutor(pool, timeout_ms=timeout_ms, max_rows=3)


@pytest.mark.parametrize("sql", [
    "INSERT INTO retail.countries (name) VALUES ('Atlantis')",
    "UPDATE retail.invoices SET customer_id = NULL",
    "DELETE FROM retail.invoice_lines",
    "DROP TABLE retail.invoice_lines",
    "CREATE TABLE retail.evil (x int)",
])
async def test_readonly_role_cannot_modify_even_if_validator_were_bypassed(sql):
    pool, ex = await _executor()
    try:
        with pytest.raises(QueryError) as e:
            await ex.run(sql)
        assert e.value.code in ("read_only", "permission_denied")
    finally:
        await pool.close()


async def test_readonly_role_cannot_read_app_tables_and_errors_leak_nothing():
    pool, ex = await _executor()
    try:
        with pytest.raises(QueryError) as e:
            await ex.run("SELECT * FROM public.analyses")
        assert e.value.code == "permission_denied"
        with pytest.raises(QueryError) as e:
            await ex.run("SELECT nope FROM retail.sales")
        msg = e.value.message
        assert "nope" in msg and "analyst-ro-dev" not in msg and "postgres:5432" not in msg
    finally:
        await pool.close()


async def test_timeout_and_row_cap():
    pool, ex = await _executor(timeout_ms=300)
    try:
        with pytest.raises(QueryError) as e:
            await ex.run("SELECT pg_sleep(2)")
        assert e.value.code == "query_timeout"
        r = await ex.run("SELECT * FROM retail.invoice_lines")
        assert r.row_count == 3 and r.truncated is True
    finally:
        await pool.close()


@pytest.mark.parametrize("cols,types,rows,q,expected", [
    (["total"], ["numeric"], [[10.5]], "", "metric"),
    (["month", "revenue"], ["timestamp", "numeric"], [["2011-01-01", 1], ["2011-02-01", 2]], "", "line"),
    (["country", "revenue"], ["text", "numeric"], [["UK", 5], ["DE", 3]], "top countries", "bar"),
    (["country", "revenue"], ["text", "numeric"], [["UK", 5], ["DE", 3]], "revenue share by country", "donut"),
    (["a", "b", "c"], ["text", "text", "text"], [["x", "y", "z"]], "", "table"),
    ([], [], [], "", "table"),
])
def test_chart_choice_is_deterministic(cols, types, rows, q, expected):
    assert choose_chart(cols, types, rows, q)["type"] == expected


def test_summary_number_check_catches_invented_numbers():
    from app.services.summary_guard import compute_facts, fallback_summary, summary_is_grounded
    cols, types = ["month", "revenue_gbp"], ["timestamp", "numeric"]
    rows = [["2011-01-01T00:00:00", 671992.41], ["2011-03-01T00:00:00", 691265.94], ["2011-07-01T00:00:00", 689397.74]]
    facts = compute_facts(cols, types, rows)
    assert facts["max"] == {"label": "2011-03-01T00:00:00", "value": 691265.94}
    assert summary_is_grounded("Revenue peaked in March 2011 at £691,265.94.", rows, facts)
    assert summary_is_grounded("Total across the 3 months was 2,052,656.09.", rows, facts)
    assert not summary_is_grounded("July was highest at £689,397.74 and grew 12.5% month over month.", rows, facts)
    assert not summary_is_grounded("Revenue reached £700,000.", rows, facts)
    fb = fallback_summary("What was the monthly revenue?", facts)
    assert "691,265.94 (2011-03-01)" in fb and "Lowest revenue_gbp: 671,992.41" in fb
