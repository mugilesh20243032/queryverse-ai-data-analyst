"""Chart choice: code lists the charts VALID for the data; the question's intent picks the default; the chart agent may only
choose among the valid ones. Before this, "top N by X" always came out as bars or a donut whatever the question asked."""
import pytest

from app.services.charts import choose_chart, intent_of, profile

MONTHS = [f"2011-{m:02d}-01" for m in range(1, 13)]
COUNTRIES = ["Netherlands", "EIRE", "Germany", "France", "Australia", "Spain", "Switzerland", "Belgium", "Sweden", "Japan"]


@pytest.mark.parametrize("q, intent", [
    ("Monthly revenue in 2011", "trend"), ("What share of revenue comes from each country?", "share"),
    ("Distribution of invoice totals", "distribution"), ("Unit price versus quantity sold", "relationship"),
    ("Revenue by country", "geography"), ("How concentrated is revenue across products?", "concentration"),
    ("Top 10 products by revenue", "ranking"), ("How many invoices are there?", None),
])
def test_intent(q, intent):
    assert intent_of(q) == intent


def test_roles_include_places_text_months_and_ids():
    roles = [c.role for c in profile(["month", "country", "stock_code", "revenue", "pct_share", "median"],
                                     ["text", "text", "text", "numeric", "numeric", "numeric"],
                                     [["2011-01", "UK", "A1", 1.0, 0.5, 2.0], ["2011-02", "DE", "B2", 2.0, 0.5, 3.0]])]
    assert roles == ["time", "geo", "id", "measure", "share", "quartile"]


def test_two_measures_on_different_scales_over_time_get_bars_and_a_line():
    rows = [[m, 100000.0 + i * 5000, 300 + i * 7] for i, m in enumerate(MONTHS)]
    c = choose_chart(["month", "revenue", "orders"], ["timestamp", "numeric", "int"], rows, "Monthly revenue and number of orders")
    assert c["type"] == "combo" and c["y"] == ["revenue", "orders"] and "line" in c["alternatives"]


def test_places_offer_a_map_and_geography_questions_default_to_it():
    rows = [[c, 1000.0 - i * 50] for i, c in enumerate(COUNTRIES)]
    c = choose_chart(["country", "revenue"], ["text", "numeric"], rows, "Revenue by country")
    assert c["type"] == "map" and {"map", "hbar", "treemap", "pareto"} <= set(c["alternatives"]) and "donut" not in c["alternatives"]
    assert choose_chart(["country", "revenue"], ["text", "numeric"], rows, "Top countries by revenue")["type"] in ("bar", "hbar")


def test_shares_use_a_donut_for_few_parts_and_a_treemap_for_many():
    few = [[c, 10.0 + i] for i, c in enumerate(COUNTRIES[:5])]
    assert choose_chart(["country", "revenue"], ["text", "numeric"], few, "share of revenue by country")["type"] == "donut"
    many = [[f"Genre {i}", 50.0 - i] for i in range(20)]
    c = choose_chart(["genre", "tracks"], ["text", "int"], many, "What share of tracks does each genre have?")
    assert c["type"] == "treemap" and "donut" not in c["alternatives"]


def test_concentration_gets_a_pareto():
    rows = [[f"PRODUCT {i}", 1000.0 / (i + 1)] for i in range(20)]
    q = "How concentrated is revenue across the top 20 products?"
    assert choose_chart(["description", "revenue"], ["text", "numeric"], rows, q)["type"] == "pareto"


def test_many_items_with_two_or_three_measures_become_points():
    rows = [[f"P{i}", 1.0 + i % 7, 100 + i * 3, 10.0 * i] for i in range(50)]
    c = choose_chart(["description", "avg_price", "units", "revenue"], ["text", "numeric", "int", "numeric"], rows, "price versus units")
    assert c["type"] in ("scatter", "bubble") and c["label"] == "description" and c.get("size") == "revenue"


def test_raw_values_per_group_become_a_box_plot():
    rows = [[g, float(i % 13 + j)] for j, g in enumerate(["Rock", "Jazz", "Metal"]) for i in range(30)]
    c = choose_chart(["genre", "minutes"], ["text", "numeric"], rows, "Track length distribution by genre")
    assert c["type"] == "box" and c["box"] == "raw"


def test_precomputed_quartiles_become_a_box_plot():
    rows = [["Rock", 1.0, 3.0, 4.0, 5.0, 9.0], ["Jazz", 2.0, 4.0, 5.0, 6.0, 8.0]]
    c = choose_chart(["genre", "min", "q1", "median", "q3", "max"], ["text"] + ["numeric"] * 5, rows)
    assert c["type"] == "box" and c["box"] == "quartiles"


def test_one_measure_over_many_rows_offers_histogram_and_box():
    c = choose_chart(["total"], ["numeric"], [[float(i)] for i in range(40)], "Distribution of invoice totals")
    assert c["type"] == "histogram" and "box" in c["alternatives"]


def test_text_months_are_time_not_categories():
    rows = [[m[:7], 10.0 + i] for i, m in enumerate(MONTHS)]
    assert choose_chart(["month", "revenue"], ["text", "numeric"], rows, "revenue per month")["type"] == "line"


def test_every_choice_explains_itself_and_stays_within_the_valid_options():
    rows = [[c, 10.0 + i] for i, c in enumerate(COUNTRIES[:4])]
    c = choose_chart(["country", "revenue"], ["text", "numeric"], rows, "share of revenue", prefer="map")
    assert c["type"] == "map" and c["reason"] == "Map: as you asked."
    asked = choose_chart(["country", "revenue"], ["text", "numeric"], rows, "show that as a table", prefer="table")
    assert asked["type"] == "table" and asked["reason"] == "Table: as you asked."
    bad = choose_chart(["country", "revenue"], ["text", "numeric"], rows, prefer="box")
    assert bad["requested_unavailable"] == "box" and bad["type"] in bad["alternatives"]


async def test_the_chart_agent_only_picks_among_valid_charts(client, app, script):
    from .conftest import ask
    deps = app.state.runner.deps
    deps.chart_agent = True
    try:
        script.chart_pick = {"thought": "Shares.", "chart": "treemap", "reason": "Shows each country's share of revenue"}
        a = await ask(client, app, "Revenue by country")
        assert a["chart"]["type"] == "treemap" and a["chart"]["picked_by"] == "agent" and a["chart"]["rule_choice"] == "map"
        assert a["chart"]["reason"] == "Treemap: shows each country's share of revenue."
        script.chart_pick = {"thought": "Invalid.", "chart": "box", "reason": "nope"}
        b = await ask(client, app, "Revenue by country")
        assert b["chart"]["type"] == "map" and b["chart"]["picked_by"] == "rules"       # box isn't valid here: ignored
    finally:
        deps.chart_agent = False


def test_a_total_with_its_share_column_is_one_quantity_for_share_charts():
    # eval V6/V17: (country, total_revenue, share_of_total) offered only bars/combo/scatter, never a donut
    rows = [[c, 100.0 - 10 * i, round((100.0 - 10 * i) / 350, 3)] for i, c in enumerate(COUNTRIES[:5])]
    ch = choose_chart(["country", "total_revenue", "share_of_total"], ["text", "numeric", "numeric"], rows,
                      "What share of revenue comes from each of the top 5 countries?")
    assert ch["type"] == "donut" and ch["y"] == ["total_revenue"]
    assert {"treemap", "pareto"} <= set(ch["alternatives"])


def test_a_prefixed_year_column_is_a_calendar_dimension():
    # eval V28: (category_name, order_year, total_revenue) was read as two measures and drawn as one bar per row
    rows = [[cat, y, 1000.0 * (i + 1) + y % 10] for i, cat in enumerate(["Beverages", "Condiments", "Seafood"]) for y in (1996, 1997, 1998)]
    ch = choose_chart(["category_name", "order_year", "total_revenue"], ["text", "int", "numeric"], rows, "Revenue by category and year")
    assert ch["x"] == "order_year" and ch["series"] == "category_name"
    assert ch["type"] in ("line", "stacked_bar", "grouped_bar", "heatmap")
