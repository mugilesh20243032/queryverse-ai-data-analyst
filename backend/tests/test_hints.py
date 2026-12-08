"""Schema-error and repeat hints: they must point at the real join path, and never at an unrelated view."""
from app.agents.graph import column_hint, query_tables, repeat_hint
from app.services.schema_inspector import Catalog, Column, Table

from .conftest import GOOD_SQL, ask, step


def _t(name, cols, kind="table", pk=(), refs=()):
    return Table(name, kind, None, 0, [Column(c, "text", True) for c in cols], list(refs), list(pk))


# a slice of the airline demo schema, with its real keys
BOOKINGS = Catalog("bookings", {
    "aircrafts": _t("aircrafts", ["aircraft_code", "model", "range"], kind="view"),
    "aircrafts_data": _t("aircrafts_data", ["aircraft_code", "model", "range"], pk=["aircraft_code"]),
    "flights": _t("flights", ["flight_id", "flight_no", "aircraft_code"], pk=["flight_id"],
                  refs=["aircraft_code -> aircrafts_data.aircraft_code"]),
    "seats": _t("seats", ["aircraft_code", "seat_no", "fare_conditions"], pk=["aircraft_code", "seat_no"],
                refs=["aircraft_code -> aircrafts_data.aircraft_code"]),
    "tickets": _t("tickets", ["ticket_no", "passenger_name"], pk=["ticket_no"]),
    "ticket_flights": _t("ticket_flights", ["ticket_no", "flight_id", "fare_conditions", "amount"], pk=["ticket_no", "flight_id"],
                         refs=["flight_id -> flights.flight_id", "ticket_no -> tickets.ticket_no"]),
    "boarding_passes": _t("boarding_passes", ["ticket_no", "flight_id", "seat_no"], pk=["ticket_no", "flight_id"],
                          refs=["flight_id -> ticket_flights.flight_id", "ticket_no -> ticket_flights.ticket_no"]),
})
BAD = ("SELECT s.seat_no, t.fare_conditions, t.amount FROM bookings.seats AS s JOIN ticket_flights AS t "
       "ON s.ticket_no = t.ticket_no WHERE t.fare_conditions = 'Business' ORDER BY t.amount LIMIT 10")


def test_query_tables_resolves_aliases_and_skips_ctes():
    tables, alias = query_tables("WITH x AS (SELECT 1) SELECT * FROM bookings.seats s JOIN ticket_flights t ON true, x", BOOKINGS)
    assert tables == ["seats", "ticket_flights"] and alias["s"] == "seats" and alias["t"] == "ticket_flights"


def test_join_path_follows_foreign_keys_including_composite_keys():
    assert BOOKINGS.join_path("seats", "ticket_flights") == ["seats", "aircrafts_data", "flights", "ticket_flights"]
    assert BOOKINGS.join_sql(["ticket_flights", "boarding_passes"]) == (
        "ticket_flights JOIN boarding_passes ON ticket_flights.flight_id = boarding_passes.flight_id "
        "AND ticket_flights.ticket_no = boarding_passes.ticket_no")
    assert BOOKINGS.join_path("seats", "seats") is None


def test_unknown_column_hint_names_the_mistake_and_the_real_join_not_an_unrelated_view():
    hint = column_hint("Schema error: Unknown column: ticket_no", BOOKINGS, BAD)
    assert "The mistake: seats has no column ticket_no." in hint
    assert "ticket_no exists in: tickets, ticket_flights, boarding_passes" in hint
    assert "Use boarding_passes instead of seats: it has seat_no, ticket_no." in hint
    # the only key path between seats and ticket_flights goes through the shared aircraft: flagged, not recommended
    assert "seats and ticket_flights are NOT directly related: they only share aircrafts_data" in hint
    assert "JOIN ticket_flights ON" not in hint
    assert "Simplest fix" not in hint and "aircrafts already has" not in hint     # the old hint pushed an unrelated view


def test_view_is_still_suggested_when_it_has_the_columns():
    cat = Catalog("retail", {"sales": _t("sales", ["country", "line_total"], kind="view"),
                             "invoices": _t("invoices", ["invoice_no", "country_id"])})
    assert "retail.sales already has" in column_hint("Unknown column 'country'", cat, "SELECT country FROM invoices")
    assert "Simplest fix" not in column_hint("Unknown column 'region'", cat, "SELECT region FROM invoices")


def test_repeat_hint_shows_the_real_structure():
    hint = repeat_hint(BAD, BOOKINGS)
    assert "already ran" in hint and "bookings.seats (table)" in hint and "columns: aircraft_code text, seat_no text" in hint
    assert "NOT directly related" in hint


def test_fan_out_detection_allows_real_links():
    assert BOOKINGS.fan_out(["seats", "aircrafts_data", "flights"]) == "aircrafts_data"
    assert BOOKINGS.fan_out(["boarding_passes", "ticket_flights", "flights"]) is None          # child -> parent -> parent
    assert BOOKINGS.fan_out(["tickets", "ticket_flights", "flights"]) is None                  # a real bridge table
    assert "ticket_flights.flight_id = boarding_passes.flight_id" in column_hint(
        "Unknown column: seat_no", BOOKINGS, "SELECT bp.seat_no, t.amount FROM ticket_flights t JOIN boarding_passes bp ON t.x = bp.x")


async def test_repeated_queries_do_not_use_up_the_query_budget(client, app, script):
    bad = step(sql="SELECT country, SUM(revenue) FROM sales GROUP BY country")
    script.queue = [bad, bad, bad, bad, bad, step(sql=GOOD_SQL)]     # max_query_attempts=4 in the test settings
    a = await ask(client, app, "Revenue by country please")
    assert a["status"] == "completed", a
    assert len(a["attempts"]) == 2 and all("already ran" in s["observation"] for s in a["steps"][1:5])
    assert "retail.sales (view)" in a["steps"][1]["observation"]


async def test_find_value_on_a_column_name_says_so(client, app, script):
    script.queue = [step("find_value", value="customer_id"), step(sql=GOOD_SQL)]
    a = await ask(client, app, "Revenue by country please")
    assert "is a COLUMN name, not a value" in a["steps"][0]["observation"]


def test_summary_facts_ignore_identifier_columns():
    from app.services.summary_guard import compute_facts
    f = compute_facts(["flight_id", "flight_no", "amount"], ["int", "text", "numeric"], [[27723, "PG0297", 9100.0], [11029, "PG0588", 9500.0]])
    assert f["measure"] == "amount" and f["min"] == {"label": "PG0297", "value": 9100.0}
    assert "measure" not in compute_facts(["flight_id"], ["int"], [[1], [2]])


def test_fan_out_hint_names_the_table_that_really_links():
    # the model's real second attempt: seats joined to ticket_flights on a column ticket_flights doesn't have
    sql = ("SELECT s.seat_no, tf.fare_conditions, tf.amount FROM seats s JOIN ticket_flights tf "
           "ON s.aircraft_code = tf.aircraft_code AND s.fare_conditions = 'Business'")
    hint = column_hint("Schema error: Unknown column: aircraft_code", BOOKINGS, sql)
    assert "The mistake: ticket_flights has no column aircraft_code." in hint
    assert "seat_no is also in boarding_passes, which IS linked to ticket_flights: ticket_flights JOIN boarding_passes ON " \
           "ticket_flights.flight_id = boarding_passes.flight_id AND ticket_flights.ticket_no = boarding_passes.ticket_no" in hint
