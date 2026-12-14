"""Computed insights: shares, gaps, changes, ratios and incomplete periods are calculated in code, so the answer can say
what a result means without the model doing arithmetic (which the grounding check would reject anyway)."""
from datetime import date

from app.services.insights import compute_insights, periods
from app.services.summary_guard import compute_facts, summary_is_grounded

from .conftest import ask, step


def kinds(items):
    return {i.kind: i for i in items}


def test_ranking_cut_off_by_limit_states_its_share_of_the_whole():
    rows = [["A", 50.0], ["B", 30.0], ["C", 10.0]]
    got = kinds(compute_insights(["product", "revenue"], ["text", "numeric"], rows, scope={"count": 40, "totals": {"revenue": 400.0}}))
    assert got["share_of_scope"].numbers[0] == 22.5           # 90 of 400
    assert "across 40 product values" in got["share_of_scope"].text
    assert got["leader_share"].text == "A accounts for 12.5% of all revenue."
    assert got["leader_gap"].numbers[0] == 66.7 and "ahead of B (30)" in got["leader_gap"].text


def test_a_complete_ranking_states_the_leaders_share_and_the_top_3():
    rows = [[c, v] for c, v in zip("ABCDEF", [85.0, 5, 4, 3, 2, 1], strict=True)]
    got = kinds(compute_insights(["country", "revenue"], ["text", "numeric"], rows))
    assert got["leader_share"].numbers[0] == 85.0 and "of the total revenue" in got["leader_share"].text
    assert got["top3_share"].numbers[0] == 94.0
    assert "share_of_scope" not in got


def test_averages_are_never_summed_into_shares():
    rows = [["A", 12.5], ["B", 10.0], ["C", 9.0]]
    got = kinds(compute_insights(["product", "avg_price"], ["text", "numeric"], rows))
    assert "leader_share" not in got and "top3_share" not in got
    assert "leader_gap" in got                                 # a gap between averages is still meaningful


def test_monthly_trend_flags_an_incomplete_last_month_and_leaves_it_out_of_the_change():
    rows = [[f"2011-{m:02d}-01T00:00:00", v] for m, v in zip(range(9, 13), [100.0, 150.0, 200.0, 40.0], strict=True)]
    cov = {"min": date(2010, 12, 1), "max": date(2011, 12, 9), "column": "sales.invoice_date"}
    got = kinds(compute_insights(["month", "revenue"], ["timestamp", "numeric"], rows, coverage=cov))
    p = got["partial_period"]
    assert p.caveat and p.text.startswith("December 2011 is incomplete: the data ends on 2011-12-09 (9 days of the month)")
    assert got["trend_change"].numbers[0] == 100.0 and "November 2011" in got["trend_change"].text   # Sep -> Nov, not -> Dec
    assert "lowest: September 2011" in got["peak"].text          # the partial month is not "the lowest"
    assert "drop" not in got.get("biggest_move", p).text


def test_a_year_column_and_an_incomplete_first_year():
    rows = [[1996, 200.0], [1997, 600.0], [1998, 400.0]]
    cov = {"min": date(1996, 7, 4), "max": date(1998, 5, 6), "column": "orders.order_date"}
    got = compute_insights(["order_year", "revenue"], ["int", "numeric"], rows, coverage=cov)
    texts = " ".join(i.text for i in got)
    assert "1996 is incomplete: the data starts on 1996-07-04" in texts and "1998 is incomplete" in texts
    assert periods("order_year", "calendar", [1996, 1997])[0] == "year"


def test_two_measures_give_a_ratio_and_a_correlation_that_is_not_a_cause():
    rows = [[f"C{i}", 100.0 * i, 10 * i + (i % 3)] for i in range(1, 11)]
    got = kinds(compute_insights(["country", "revenue", "orders"], ["text", "numeric", "int"], rows))
    assert got["ratio"].text.startswith("Overall revenue per order: ")
    assert got["correlation"].numbers[0] > 0.9 and "not a cause" in got["correlation"].text


def test_two_dimensions_name_the_leading_series():
    rows = [["2011-01-01", "UK", 80.0], ["2011-01-01", "DE", 20.0], ["2011-02-01", "UK", 60.0], ["2011-02-01", "DE", 40.0]]
    got = kinds(compute_insights(["month", "country", "revenue"], ["date", "text", "numeric"], rows))
    assert got["series_leader"].text.startswith("UK accounts for 70.0% of the revenue shown")


def test_unlabelled_rows_are_called_out():
    rows = [[None, 50.0], ["C1", 30.0], ["C2", 20.0]]
    got = kinds(compute_insights(["customer_name", "spend"], ["text", "numeric"], rows))
    assert got["missing_label"].caveat and got["missing_label"].numbers[0] == 50.0


def test_distribution_of_raw_values():
    rows = [[float(v)] for v in [1, 2, 2, 3, 3, 3, 4, 4, 5, 30]]
    got = kinds(compute_insights(["order_total"], ["numeric"], rows))
    assert got["distribution"].text.startswith("Median order total: 3; 90% of values are at or below 5; the largest (30) is 10.0× the median")


def test_insight_numbers_pass_the_grounding_check_and_invented_ones_still_fail():
    rows = [["A", 50.0], ["B", 30.0], ["C", 20.0]]
    facts = compute_facts(["product", "revenue"], ["text", "numeric"], rows)
    items = [i.as_dict() for i in compute_insights(["product", "revenue"], ["text", "numeric"], rows)]
    extra = [n for i in items for n in i["numbers"]]
    assert summary_is_grounded("A has 50% of revenue, 66.7% ahead of B.", rows, facts, extra)
    assert not summary_is_grounded("A has 61.3% of revenue.", rows, facts, extra)


async def test_the_answer_carries_insights_and_a_limited_ranking_knows_its_whole(client, app, script):
    script.queue = [step(sql="SELECT country, ROUND(SUM(line_total), 2) AS revenue_gbp FROM sales GROUP BY country ORDER BY 2 DESC LIMIT 2")]
    script.summary = {"summary": "France and the United Kingdom lead; together they are 76.7% of all revenue.", "key_findings": []}
    a = await ask(client, app, "Top 2 countries by revenue")
    got = {i["kind"]: i for i in a["insights"]}
    assert got["share_of_scope"]["numbers"][:2] == [76.7, 100.65] and "across 3 country values" in got["share_of_scope"]["text"]
    assert a["summary_source"] == "model"                       # 76.7% is a computed insight, so the model may say it


async def test_an_incomplete_month_is_stated_even_when_the_model_leaves_it_out(client, app, script):
    script.queue = [step(sql="SELECT date_trunc('month', invoice_date) AS month, ROUND(SUM(line_total), 2) AS revenue_gbp "
                             "FROM sales GROUP BY 1 ORDER BY 1")]
    script.summary = {"summary": "Revenue fell to 8.85 in March.", "key_findings": []}
    a = await ask(client, app, "Monthly revenue")
    assert any(i["kind"] == "partial_period" and i["text"].startswith("March 2011 is incomplete") for i in a["insights"])
    assert "March 2011 is incomplete: the data ends on 2011-03-01" in a["summary"]


def test_a_year_or_month_number_column_is_never_summarised_as_the_measure():
    # live: "Highest year: 2,011.00 ... Sum of year across rows: 4,021.00"
    from app.services.summary_guard import fallback_summary
    rows = [[2010, 778008.0], [2011, 9494111.0]]
    facts = compute_facts(["year", "total_revenue"], ["int", "numeric"], rows)
    assert facts["measure"] == "total_revenue" and facts["max"] == {"label": 2011, "value": 9494111.0}
    text = fallback_summary("Revenue per year", facts, ["year", "total_revenue"], ["int", "numeric"], rows)
    assert "Sum of year" not in text and "Highest total_revenue: 9,494,111.00 (2011)" in text


def test_month_numbers_without_a_year_still_get_a_trend():
    rows = [[m, 30.0 + m] for m in range(1, 13)]
    got = kinds(compute_insights(["month", "order_count"], ["int", "int"], rows))
    assert got["trend_change"].text == "Order count went from 31 in January to 42 in December: +35.5%."
    assert "partial_period" not in got


def test_a_ratio_is_always_the_amount_per_count():
    rows = [["USA", 352, 708000.0], ["Germany", 328, 640000.0], ["Brazil", 203, 300000.0]]
    got = kinds(compute_insights(["country", "order_count", "total_revenue"], ["text", "int", "numeric"], rows))
    assert got["ratio"].text.startswith("Overall total revenue per order: ") and "USA: 2,011" in got["ratio"].text


def test_a_measure_named_total_is_not_called_the_total_total():
    from app.services.insights import compute_insights
    ins = compute_insights(["country", "total_revenue"], ["text", "numeric"], [["Netherlands", 60.0], ["EIRE", 40.0]],
                           scope=None, coverage=None, additive={"total_revenue"})
    texts = " ".join(i.text for i in ins)
    assert "of the total revenue" in texts and "total total" not in texts


def test_a_list_cut_by_the_row_limit_says_how_many_there_are_in_all():
    from app.services.insights import compute_insights
    rows = [[f"Hero {i}"] for i in range(500)]
    ins = compute_insights(["superhero_name"], ["text"], rows, scope={"count": 750, "totals": {}})
    assert [(i.kind, i.text, i.caveat) for i in ins] == [("cut_off", "Showing 500 of 750 (superhero name): the row limit cut the list.", True)]
    assert compute_insights(["superhero_name"], ["text"], rows[:20], scope=None) == []
