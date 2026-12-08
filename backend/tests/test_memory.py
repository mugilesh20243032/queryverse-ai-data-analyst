"""Chat memory: follow-ups are detected by code as well as the model, earlier ANSWERS (values, not only questions) reach both the
rewrite and the agent, failed turns are remembered, and answers that don't fit the question are flagged (wrong table, hidden tie,
information the data doesn't have)."""
import pytest

from app.agents.graph import ids_only, missing_concept, topic_gap
from app.services.intent import follow_up_signal
from app.services.memory import DETAILED_TURNS, last_answered, memory_text

from .conftest import chat_turn, login, step

# the chat that motivated this (chinook): whether code alone must treat each message as a follow-up
USER_CHAT = [
    ("which artist have most albums?", False),
    ("list out top 5 of them", True),
    ("any artist name lana starts from?", False),
    ("which year these artist belongs to?", True),
    ("list out the top 10 songs which have highest duration", False),
    ("which song got purchased more?", False),
    ("by whom?", True),
    ("i mean which song got purchased more and by whom?", True),
    ("can you mention the name of the customer?", True),
]
STANDALONE = ["Top 5 countries by revenue?", "revenue by country", "How much did sales drop this year?", "Which customers bought the most tracks?",
              "How many tracks are in the album Facelift?", "What is the name of the longest song?", "Who is the customer that spent the most?",
              "In which country do most customers live?", "For each genre, how many tracks are there?", "Show monthly revenue for 2011",
              "What does this dataset contain?"]
FOLLOW_UPS = ["and for France?", "what about Germany?", "only 2011", "in 2010?", "who bought that song?", "same for last year",
              "I meant by quantity", "show those as a list", "how many did they sell?", "which country is she from?",
              "how much revenue did it make in total?", "who is her manager?", "and when was he hired?"]


@pytest.mark.parametrize(("message", "expected"), USER_CHAT)
def test_the_reported_chat_is_classified_by_code(message, expected):
    assert bool(follow_up_signal(message)) is expected


@pytest.mark.parametrize("message", STANDALONE)
def test_complete_questions_are_left_to_the_model(message):
    assert follow_up_signal(message) is None


@pytest.mark.parametrize("message", FOLLOW_UPS)
def test_references_and_fragments_are_follow_ups(message):
    assert follow_up_signal(message)


def _turn(n: int, **kw) -> dict:
    base = {"turn": n, "question": f"question {n}", "understood": f"question {n}", "status": "completed", "kind": "question",
            "sql": f"SELECT {n}", "columns": ["name", "albums"], "types": ["text", "int"], "rows": [["Iron Maiden", 21], ["Led Zeppelin", 14]],
            "row_count": 2, "truncated": False, "explanation": "", "summary": f"answer {n}", "error": None, "chart": "bar"}
    return {**base, **kw}


def test_memory_shows_recent_answers_with_their_values_and_older_ones_as_a_gist():
    ctx = [_turn(1, rows=[["Old Band", 3]], summary="Old Band leads"), *[_turn(n) for n in range(2, 2 + DETAILED_TURNS)]]
    text = memory_text(ctx)
    assert "Iron Maiden | 21" in text and "Led Zeppelin | 14" in text and "SELECT 4" in text
    assert "Old Band | 3" not in text and "Old Band leads" in text          # turn 1 is only a gist
    assert "Old Band | 3" in memory_text(ctx, focus=1)                        # ... unless a follow-up points at it
    assert "SELECT" not in memory_text(ctx, with_sql=False)


def test_memory_states_failed_and_unanswerable_turns_and_long_results():
    big = _turn(3, rows=[[f"Band {i}", i] for i in range(40)], row_count=40)
    ctx = [_turn(1, status="failed", summary=None), _turn(2, status="needs_clarification", error="The data has no likes or ratings."), big]
    text = memory_text(ctx)
    assert "Turn 1" in text and "failed, no answer" in text
    assert "not answerable from the data: The data has no likes or ratings." in text
    assert "Band 4 | 4" in text and "Band 5 | 5" not in text and "+35 more rows" in text
    assert last_answered(ctx)["turn"] == 3 and last_answered(ctx[:2]) is None


async def test_a_reference_the_model_misses_still_gets_the_earlier_values(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    first = await chat_turn(client, app, cid, "Revenue by country", h)
    assert first["rows"][0][0] == "France"
    # the model wrongly says "not a follow-up": the code-side signal ("by whom") overrides it
    script.follow_up = {"thought": "A new question.", "is_follow_up": False, "refers_to_turn": 0, "standalone_question": "by whom?"}
    b = await chat_turn(client, app, cid, "by whom?", h)
    assert b["kind"] == "follow_up" and b["context_turns"] == [1]
    rewrite_prompt = next(p for p, c in zip(script.prompts, script.calls, strict=True) if c == "FollowUp")
    assert "France | 51.0" in rewrite_prompt and "IS a follow-up" in rewrite_prompt and "SELECT" not in rewrite_prompt
    agent = " ".join(m["content"] for m in app.state.runner.deps.sql_llm.calls[-2]["messages"])
    assert "Earlier in this chat" in agent and "France | 51.0" in agent


async def test_the_turn_a_follow_up_points_at_is_recorded_and_shown_in_full(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    await chat_turn(client, app, cid, "Revenue by country", h)
    script.follow_up = {"thought": "New.", "is_follow_up": False, "refers_to_turn": 0, "standalone_question": "x"}
    for q in ("Which products sell best?", "How many invoices are there?", "What is the average order value?"):
        await chat_turn(client, app, cid, q, h)
    script.follow_up = {"thought": "Refers to the country ranking.", "is_follow_up": True, "refers_to_turn": 1,
                        "standalone_question": "Which customers are in France?"}
    e = await chat_turn(client, app, cid, "who are the customers in the first one?", h)
    assert e["kind"] == "follow_up" and e["context_turns"] == [1] and e["standalone_question"] == "Which customers are in France?"
    agent = " ".join(m["content"] for m in app.state.runner.deps.sql_llm.calls[-2]["messages"])
    assert "Turn 1:" in agent and "France | 51.0" in agent          # turn 1 is older than the last 3, but it is the focus


async def test_a_complete_new_question_does_not_drag_the_chat_along(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    await chat_turn(client, app, cid, "Revenue by country", h)
    script.follow_up = {"thought": "A different subject.", "is_follow_up": False, "refers_to_turn": 0,
                        "standalone_question": "How many invoices are there?"}
    b = await chat_turn(client, app, cid, "How many invoices are there?", h)
    assert b["kind"] == "question" and b["context_turns"] == [] and b["standalone_question"] == "How many invoices are there?"
    agent = " ".join(m["content"] for m in app.state.runner.deps.sql_llm.calls[-2]["messages"])
    assert "Earlier in this chat" not in agent


async def test_failed_turns_are_remembered_and_charts_redraw_the_last_real_answer(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    first = await chat_turn(client, app, cid, "Revenue by country", h)
    script.queue = [step("not_in_data", message="The data has no stock levels; the closest measure is units sold.")]
    b = await chat_turn(client, app, cid, "Which product is out of stock?", h)
    assert b["status"] == "needs_clarification" and b["error_code"] == "not_in_data"
    assert b["error"] == "The data has no stock levels; the closest measure is units sold."
    c = await chat_turn(client, app, cid, "show it as a pie chart", h)
    assert c["kind"] == "revisualize" and c["rows"] == first["rows"] and c["context_turns"] == [1]
    script.follow_up = {"thought": "Asks about turn 2.", "is_follow_up": True, "refers_to_turn": 2, "standalone_question": "Which product sold most?"}
    await chat_turn(client, app, cid, "ok, then by purchases", h)
    rewrite_prompt = [p for p, k in zip(script.prompts, script.calls, strict=True) if k == "FollowUp"][-1]
    assert "not answerable from the data: The data has no stock levels" in rewrite_prompt


async def test_an_answer_from_an_unrelated_table_gets_one_chance_to_be_fixed(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    wrong = "SELECT name FROM retail.countries ORDER BY name"
    right = "SELECT customer_id FROM retail.customers ORDER BY customer_id"
    script.queue = [step(sql=wrong), step(sql=right)]
    a = await chat_turn(client, app, cid, "Which customers do we have?", h)
    assert a["status"] == "completed" and a["sql"].startswith("SELECT customer_id")
    first = a["steps"][0]
    assert first["status"] == "warning" and "doesn't read it" in first["observation"] and "retail.customers" in first["observation"]


def test_topic_gap_accepts_key_columns_and_views(app):
    cat = app.state.runner.deps.catalog
    assert topic_gap("Which customers do we have?", ["countries"], cat) == ["customers"]
    assert topic_gap("Which customers do we have?", ["invoices"], cat) == []          # invoices.customer_id covers it
    assert topic_gap("Revenue per country and customer", ["sales"], cat) == []        # a view combines tables
    assert topic_gap("How many invoices in 2011?", ["invoices"], cat) == []


async def test_a_hidden_tie_is_flagged_and_stated_in_the_answer(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    top1 = ("SELECT c.name AS country, COUNT(*) AS customers FROM retail.customers cu JOIN retail.countries c ON c.country_id = cu.country_id "
            "GROUP BY c.name ORDER BY customers DESC LIMIT 1")
    script.queue = [step(sql=top1), step("accept_result", message="One country is enough.")]
    a = await chat_turn(client, app, cid, "Which country has the most customers?", h)
    assert a["status"] == "completed" and a["row_count"] == 1
    assert a["steps"][0]["status"] == "warning" and "3 rows share the top value 1" in a["steps"][0]["observation"]
    assert "this is a tie: 3 rows share the top customers of 1" in a["summary"]
    assert any(c["code"] == "tied_top" for c in a["checks"])


async def test_a_unique_top_answer_is_not_flagged_as_a_tie(client, app, script):
    h = await login(client)
    script.queue = [step(sql="SELECT name, goals FROM mini.players ORDER BY 2 DESC LIMIT 1")]
    mini = (await client.post("/api/v1/conversations", json={"dataset": "mini"}, headers=h)).json()["id"]
    r = await client.post(f"/api/v1/conversations/{mini}/messages", json={"question": "Who scored the most goals?"}, headers=h)
    for ws in app.state.workspaces.values():
        await ws.runner.wait_idle()
    a = (await client.get(f"/api/v1/analytics/questions/{r.json()['id']}")).json()
    assert a["status"] == "completed" and a["rows"] == [["Ada", 7]] and "tie" not in (a["summary"] or "").lower()
    assert not any(c["code"] == "tied_top" for c in a["checks"])


async def test_questions_about_things_the_data_does_not_record_are_answered_honestly(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    before = script.calls.count("AgentStep")
    a = await chat_turn(client, app, cid, "Which product do most people like?", h)
    assert a["status"] == "needs_clarification" and a["error_code"] == "not_in_data" and a["rows"] == []
    assert "no likes or favourites data" in a["error"] and "closest measure it has is purchases" in a["error"]
    assert script.calls.count("AgentStep") == before                     # decided before any query was written
    await chat_turn(client, app, cid, "Revenue by country", h)
    script.follow_up = {"thought": "About the customers.", "is_follow_up": True, "refers_to_turn": 2,
                        "standalone_question": "What ratings did customers in France give?"}
    c = await chat_turn(client, app, cid, "what ratings did they give?", h)
    assert c["kind"] == "follow_up" and c["error_code"] == "not_in_data" and "no ratings or reviews data" in c["error"]


def test_concepts_are_only_missing_when_no_column_records_them(app):
    cat = app.state.runner.deps.catalog
    assert missing_concept("Which song do most people like?", cat) == "likes or favourites"
    assert missing_concept("Which product has the best customer reviews?", cat) == "ratings or reviews"
    assert missing_concept("When was this band founded?", cat) == "founding dates"
    for q in ("Show products like the cakestand", "Which product sold the most?", "Revenue by country", "Who scored the most goals?"):
        assert missing_concept(q, cat) is None


def test_id_only_answers_to_which_questions_are_flagged(app):
    cat = app.state.runner.deps.catalog
    assert ids_only("Which product sold the most units?", ["stock_code", "units"], ["text", "int"], cat) == ["stock_code"]
    assert ids_only("Which product sold the most units?", ["stock_code", "description", "units"], ["text", "text", "int"], cat) == []
    assert ids_only("Which stock code sold the most?", ["stock_code", "units"], ["text", "int"], cat) == []
    assert ids_only("Which customer spent the most?", ["customer_id", "spent"], ["int", "numeric"], cat) == []   # no name exists
