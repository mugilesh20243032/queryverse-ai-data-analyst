"""Question types: every answer says what kind it is. Why-questions get the measurable factors and a note that the data can't
show causes; reasons nobody recorded are "not in the data"; vague questions ask the user to choose. Modelled on a reported
retail chat where "why ...?", "how does it generate ...?" and "what is the cancellation reason?" all re-ran a ranking."""
import pytest

from app.services.question_type import WHY_NOTE, classify, names_something, vocabulary
from app.services.summary_guard import summary_is_grounded

from .conftest import chat_turn, login, step


@pytest.mark.parametrize("q, kind", [
    ("why the top 3 products generated most revenue? what is the reason?", "why"),
    ("can i know how it generates the most revenue?", "why"),
    ("why did it grow?", "why"),
    ("why is she the top performer?", "why"),
    ("What drives revenue in Germany?", "why"),
    ("what is the cancellation reason?", "event_reason"),
    ("Why do customers return products?", "event_reason"),
    ("What is the reason orders were shipped late?", "event_reason"),
    ("show me the data", "vague"),
    ("how are we doing?", "vague"),
    ("what's the best one?", "vague"),
    ("Which 10 products generated the most revenue?", "answer"),
    ("Which products were cancelled most often?", "answer"),
    ("Show me the best selling products", "answer"),
    ("How many invoices were there in 2011?", "answer"),
    ("Revenue by country", "answer"),
    ("How many customers are from Germany?", "answer"),
    ("Write me a poem about the sea", "answer"),          # off-topic, not vague: the agent says it is not about the data
])
def test_question_kinds(app, q, kind):
    cat = app.state.runner.deps.catalog
    assert classify(q, q, cat).kind == kind


def test_a_recorded_reason_column_is_queried_not_refused(app):
    from dataclasses import replace
    cat = app.state.runner.deps.catalog
    tbl = cat.tables["invoices"]
    col = replace(tbl.columns[0], name="cancel_reason")
    with_reason = replace(cat, tables={**cat.tables, "invoices": replace(tbl, columns=[*tbl.columns, col])})
    assert classify("what is the cancellation reason?", "what is the cancellation reason?", with_reason).kind == "answer"


def test_the_vocabulary_comes_from_the_schema(app):
    vocab = vocabulary(app.state.runner.deps.catalog)
    assert {"invoice", "customer", "country", "product", "description"} <= vocab
    assert names_something("Which countries do we sell to?", vocab) and not names_something("tell me something interesting", vocab)


def test_a_follow_up_that_repeats_an_earlier_question_is_redone_not_refused(app):
    cat = app.state.runner.deps.catalog
    ctx = [{"turn": 1, "question": "top products?", "understood": "Which products earn the most revenue?", "status": "completed"}]
    qt = classify("and those ones, the products?", "Which products earn the most revenue?", cat, ctx, follow_up=True)
    assert qt.kind == "redo" and qt.turn == 1 and "turn 1" in qt.reason


async def test_a_why_follow_up_is_answered_with_factors_and_a_note(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    await chat_turn(client, app, cid, "Revenue by country", h)
    script.follow_up = {"thought": "Asks why.", "is_follow_up": True, "refers_to_turn": 1,
                        "standalone_question": "Why does the United Kingdom have the most revenue?"}
    factors = ("SELECT c.name AS country, count(DISTINCT i.invoice_no) AS invoices, sum(l.quantity) AS units, "
               "sum(l.line_total) AS revenue FROM retail.invoices i JOIN retail.countries c ON c.country_id = i.country_id "
               "JOIN retail.invoice_lines l ON l.invoice_no = i.invoice_no GROUP BY c.name")
    script.queue = [step(sql=factors)]
    b = await chat_turn(client, app, cid, "why is the first one so high?", h)
    assert b["status"] == "completed" and b["answer_type"] == "why" and b["notice"] == WHY_NOTE
    agent = " ".join(m["content"] for m in app.state.runner.deps.sql_llm.calls[-2]["messages"])
    assert "This is a WHY question" in agent and "MEASURABLE FACTORS" in agent


async def test_a_reason_nobody_recorded_is_not_in_the_data_with_options(client, app):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    a = await chat_turn(client, app, cid, "What is the reason for cancellations?", h)
    assert a["status"] == "needs_clarification" and a["error_code"] == "not_in_data" and a["answer_type"] == "not_in_data"
    assert "doesn't record the reason for cancellations" in a["error"]
    assert a["suggestions"][0] == "Which products have the most cancellations?" and not a["steps"]


async def test_a_vague_question_asks_to_choose_without_querying(client, app):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    a = await chat_turn(client, app, cid, "show me the data", h)
    assert a["status"] == "needs_clarification" and a["error_code"] == "vague" and a["answer_type"] == "vague"
    assert a["error"].startswith("This question is too vague") and a["suggestions"] and not a["steps"]


async def test_a_plain_question_is_typed_as_an_answer(client, app):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    a = await chat_turn(client, app, cid, "Revenue by country", h)
    assert a["status"] == "completed" and a["answer_type"] == "answer" and a["notice"] is None


async def test_a_ranking_without_its_numbers_gets_one_chance_to_add_them(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    names = "SELECT p.description FROM retail.products p ORDER BY p.description"
    counted = ("SELECT p.description, count(*) AS lines FROM retail.invoice_lines l JOIN retail.products p ON p.stock_code = l.stock_code "
               "GROUP BY p.description ORDER BY lines DESC")
    script.queue = [step(sql=names), step(sql=counted)]
    a = await chat_turn(client, app, cid, "Which products were sold most often?", h)
    assert a["steps"][0]["status"] == "warning" and "not the numbers that rank them" in a["steps"][0]["observation"]
    assert a["status"] == "completed" and len(a["columns"]) == 2


def test_a_count_in_the_summary_must_come_from_the_rows():
    rows = [["A"], ["B"], ["C"], ["D"], ["E"], ["F"], ["G"], ["H"], ["I"], ["J"]]
    facts = {"row_count": 10}
    assert not summary_is_grounded("These products were cancelled 10 times each.", rows, facts)
    assert summary_is_grounded("These are the 10 products cancelled most often.", rows, facts)
    assert summary_is_grounded("A was cancelled 184 times.", [["A", 184]], {"row_count": 1})


async def test_a_why_follow_up_keeps_its_why_when_the_rewrite_drops_it(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    await chat_turn(client, app, cid, "Revenue by country", h)
    script.follow_up = {"thought": "Total.", "is_follow_up": True, "refers_to_turn": 1,
                        "standalone_question": "What is the total revenue of France?"}
    e = await chat_turn(client, app, cid, "can i know how it generates the most revenue?", h)
    assert e["answer_type"] == "why"
    assert e["standalone_question"].startswith("What is the total revenue of France: why or how?")
