"""Data browser API: real keys for the read-only role, paginated read-only rows, value search across tables."""
from .conftest import H


async def test_schema_reports_real_primary_and_foreign_keys_to_the_read_only_role(client):
    tables = {t["name"]: t for t in (await client.get("/api/v1/analytics/schema", headers=H)).json()}
    assert tables["products"]["primary_key"] == ["stock_code"]
    assert tables["invoice_lines"]["primary_key"] == ["line_id"]
    assert tables["sales"]["primary_key"] == []                                # a view has no key
    assert set(tables["invoices"]["references"]) == {"customer_id -> customers.customer_id", "country_id -> countries.country_id"}
    assert set(tables["invoice_lines"]["references"]) == {"invoice_no -> invoices.invoice_no", "stock_code -> products.stock_code"}
    assert tables["invoice_lines"]["approx_rows"] >= 7                          # estimates come from reltuples after ANALYZE


async def test_rows_page_orders_by_primary_key_and_reports_the_total(client):
    r = (await client.get("/api/v1/analytics/tables/invoice_lines/rows", params={"limit": 3}, headers=H)).json()
    assert r["total"] == 7 and r["limit"] == 3 and r["order_by"] == "line_id" and len(r["rows"]) == 3
    assert r["columns"][:2] == ["line_id", "invoice_no"] and [x[0] for x in r["rows"]] == [1, 2, 3]
    nxt = (await client.get("/api/v1/analytics/tables/invoice_lines/rows", params={"limit": 3, "offset": 6}, headers=H)).json()
    assert [x[0] for x in nxt["rows"]] == [7]
    desc = (await client.get("/api/v1/analytics/tables/sales/rows", params={"order_by": "line_total", "desc": True, "limit": 1}, headers=H)).json()
    assert desc["rows"][0][desc["columns"].index("line_total")] == 51.0


async def test_rows_filter_text_by_contains_and_numbers_by_equality(client):
    url = "/api/v1/analytics/tables/products/rows"
    r = (await client.get(url, params={"filter_column": "description", "filter_value": "heart"}, headers=H)).json()
    assert r["total"] == 1 and r["rows"][0][0] == "A1" and r["filter"] == {"column": "description", "value": "heart"}
    r = (await client.get("/api/v1/analytics/tables/invoices/rows", params={"filter_column": "customer_id", "filter_value": "100"}, headers=H)).json()
    assert r["total"] == 2                                                        # an order and its cancellation
    r = (await client.get(url, params={"filter_column": "description", "filter_value": "100%_"}, headers=H)).json()
    assert r["total"] == 0                                                        # % and _ are literal, not wildcards


async def test_rows_reject_unknown_names_and_injection(client):
    assert (await client.get("/api/v1/analytics/tables/pg_authid/rows", headers=H)).status_code == 404
    assert (await client.get("/api/v1/analytics/tables/analyses/rows", headers=H)).status_code == 404       # app tables are not browsable
    r = await client.get("/api/v1/analytics/tables/sales/rows", params={"order_by": "country; DROP TABLE x"}, headers=H)
    assert r.status_code == 422 and "Unknown column" in r.json()["error"]["message"]
    assert (await client.get("/api/v1/analytics/tables/sales/rows", params={"limit": 500}, headers=H)).status_code == 422
    assert (await client.get("/api/v1/analytics/tables/sales/rows")).status_code == 401                     # admin or service key only


async def test_value_search_says_which_tables_contain_it(client):
    r = (await client.get("/api/v1/analytics/search", params={"value": "united kingdom"}, headers=H)).json()
    assert r["found"] and r["match"] == "exact"
    assert {(h["table"], h["column"]) for h in r["hits"]} == {("countries", "name")}
    r = (await client.get("/api/v1/analytics/search", params={"value": "UK", "table": "sales", "column": "country"}, headers=H)).json()
    assert r["found"] and r["hits"][0]["matches"][0][0] == "United Kingdom"     # abbreviation resolved
    r = (await client.get("/api/v1/analytics/search", params={"value": "Japan"}, headers=H)).json()
    assert r["found"] is False and r["hits"] == [] and "countries.name" in r["searched"]
