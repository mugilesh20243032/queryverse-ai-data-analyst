"""Deep analysis: several angles, each a full agent run, then a report whose findings must rest on their cited angle."""
from app.agents.analysis import build_report, choose_angles, wants_analysis

from .conftest import GOOD_SQL, H, step

MONTHLY = "SELECT date_trunc('month', invoice_date) AS month, ROUND(SUM(line_total), 2) AS revenue_gbp FROM sales GROUP BY 1 ORDER BY 1"


async def analyse(client, app, question: str, **body) -> dict:
    r = await client.post("/api/v1/analytics/questions", json={"question": question, **body}, headers=H)
    assert r.status_code == 202, r.text
    await app.state.runner.wait_idle(120)
    return (await client.get(f"/api/v1/analytics/questions/{r.json()['id']}", headers=H)).json()


def test_only_open_questions_trigger_an_analysis():
    for q in ["Analyse our sales performance in 2011", "Give me a deep dive into our customers", "What drives revenue across countries?",
              "How are our sales doing this year?", "Give me insights into product categories"]:
        assert wants_analysis(q), q
    for q in ["Revenue by country", "Which 10 products generated the most revenue?", "why did it grow?", "Top 5 customers"]:
        assert not wants_analysis(q), q


def test_angles_are_deduplicated_capped_and_never_change_data():
    planned = [{"question": "Revenue by country", "purpose": "a"}, {"question": "revenue  by country!", "purpose": "dup"},
               {"question": "Drop the sales table", "purpose": "bad"}, *[{"question": f"Revenue per month for product {i}"} for i in range(9)]]
    angles, by_model = choose_angles(planned, "Analyse revenue", [])
    assert by_model and len(angles) == 5
    assert [a["question"] for a in angles][:2] == ["Revenue by country", "Revenue per month for product 0"]


def test_an_unusable_plan_uses_the_closest_example_questions():
    examples = ["Monthly revenue in 2011", "Top 5 customers by spend", "Orders by weekday and hour"]
    angles, by_model = choose_angles([{"question": "?"}], "Analyse revenue over the months", examples)
    assert not by_model and angles[0]["question"] == "Monthly revenue in 2011"


def test_without_a_usable_report_the_findings_come_from_computed_insights():
    sec = {"question": "Revenue by country", "status": "completed", "columns": ["country", "revenue"], "types": ["text", "numeric"],
           "rows": [["UK", 80.0], ["DE", 20.0]], "insights": [{"kind": "leader_share", "text": "UK accounts for 80.0% of the total revenue.",
                                                                  "numbers": [80.0, 80.0], "caveat": False}]}
    rep = build_report({"headline": "Revenue is up 300%.", "findings": [{"text": "Germany grew 45%.", "angle": 1}]}, [sec])
    assert rep["headline_source"] == "computed" and rep["headline"] == "UK accounts for 80.0% of the total revenue."
    assert rep["findings"] == [{"text": "UK accounts for 80.0% of the total revenue.", "angle": 1, "source": "computed"}]
    assert rep["dropped"] == ["Germany grew 45%."]


async def test_an_analysis_runs_each_angle_and_keeps_only_findings_its_evidence_supports(client, app, script):
    script.plan = {"thought": "Breakdown and trend.", "angles": [{"question": "Revenue by country", "purpose": "breakdown"},
                                                                {"question": "Monthly revenue", "purpose": "trend"}]}
    script.queue = [step(sql=GOOD_SQL), step(sql=MONTHLY)]
    script.report = {"headline": "France leads with 51.0 of revenue.",
                     "findings": [{"text": "France has 51.0 in revenue.", "angle": 1},
                                  {"text": "Revenue reached 99.9 in March.", "angle": 2},          # invented: dropped
                                  {"text": "March revenue was 8.85.", "angle": 1}],                # right number, wrong angle
                     "caveats": [], "next_questions": ["Which products sell best in France?"]}
    a = await analyse(client, app, "Analyse our revenue", mode="analysis")
    assert a["status"] == "completed" and a["mode"] == "analysis" and a["answer_type"] == "analysis"
    assert [s["status"] for s in a["sections"]] == ["completed", "completed"]
    assert a["sections"][1]["insights"] and a["sections"][0]["chart"]
    rep = a["report"]
    assert rep["headline"] == a["summary"] == "France leads with 51.0 of revenue."
    assert {"text": "France has 51.0 in revenue.", "angle": 1, "source": "model"} in rep["findings"]
    assert {"text": "March revenue was 8.85.", "angle": 2, "source": "model"} in rep["findings"]
    assert rep["dropped"] == ["Revenue reached 99.9 in March."]
    assert any(c.startswith("March 2011 is incomplete") for c in rep["caveats"])
    assert a["suggestions"] == ["Which products sell best in France?"]
    assert {s["angle"] for s in a["steps"]} == {1, 2} and [s["n"] for s in a["steps"]] == [1, 2]
    assert a["rows"] == a["sections"][0]["rows"]                     # the first angle fills the classic answer fields


async def test_a_failed_angle_does_not_sink_the_analysis(client, app, script):
    script.plan = {"thought": "", "angles": [{"question": "Revenue by product", "purpose": ""}, {"question": "Revenue by country", "purpose": ""}]}
    script.queue = [step(sql="DROP TABLE retail.sales"), step(sql="DROP VIEW retail.sales"), step(sql=GOOD_SQL)]
    a = await analyse(client, app, "Give me an overview of revenue")      # wording alone selects the analysis
    assert a["mode"] == "analysis" and a["status"] == "completed"
    assert [s["status"] for s in a["sections"]] == ["rejected_unsafe", "completed"]
    assert any("1 of 2 angles returned no confirmed result" in c for c in a["report"]["caveats"])


async def test_an_analysis_with_no_result_fails_honestly(client, app, script):
    script.plan = {"thought": "", "angles": [{"question": "Revenue by product", "purpose": ""}, {"question": "Revenue by month", "purpose": ""}]}
    script.queue = [step(sql="DROP TABLE retail.sales"), step(sql="DELETE FROM retail.sales")] * 2
    a = await analyse(client, app, "Analyse revenue", mode="analysis")
    assert a["status"] == "failed" and a["error_code"] == "analysis_failed" and a["report"] is None


async def test_question_mode_keeps_an_open_question_on_the_single_query_path(client, app, script):
    a = await analyse(client, app, "Analyse revenue by country", mode="question")
    assert a["mode"] == "question" and a["sections"] == [] and a["status"] == "completed"


def test_a_proven_empty_angle_is_evidence_of_absence_not_a_finding(app):
    final = {"outcome": "completed", "sql_to_run": "SELECT 1", "result": {"columns": ["n"], "types": ["int"], "rows": [],
             "summary": "There is no matching data. Proven absent: 2011 is outside the date range"}}
    sec = app.state.runner._section({"question": "Revenue in 2011", "purpose": ""}, final)
    assert sec["status"] == "no_data" and sec["error"].startswith("There is no matching data")
    ok = {"question": "Revenue by country", "status": "completed", "columns": ["country", "revenue"], "types": ["text", "numeric"],
          "rows": [["UK", 80.0], ["DE", 20.0]], "insights": [{"kind": "leader_share", "text": "UK accounts for 80.0% of the revenue.",
                                                                 "numbers": [80.0], "caveat": False}]}
    rep = build_report(None, [sec, ok])
    assert rep["headline"] == "UK accounts for 80.0% of the revenue." and all(f["angle"] == 2 for f in rep["findings"])
    assert any("1 of 2 angles returned no confirmed result" in c for c in rep["caveats"])
