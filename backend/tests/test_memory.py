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


# ---------------------------------------------------------------- the "top 5 famous songs from them" chat
FAILED_SQL = ("WITH artist_albums AS (SELECT a.artist_id, COUNT(*) AS album_count FROM chinook.artist AS a JOIN chinook.album AS al "
              "ON a.artist_id = al.artist_id GROUP BY a.artist_id ORDER BY album_count DESC LIMIT 1), artist_top_songs AS (SELECT t.name "
              "AS song_name, COUNT(il.invoice_line_id) AS play_count FROM chinook.track AS t JOIN chinook.album AS al ON t.album_id = "
              "al.album_id JOIN chinook.invoice_line AS il ON t.track_id = il.track_id GROUP BY t.track_id ORDER BY play_count DESC LIMIT 5) "
              "SELECT a.name AS artist_name, ats.song_name FROM chinook.artist AS a JOIN artist_albums AS aa ON a.artist_id = aa.artist_id "
              "JOIN artist_top_songs AS ats ON a.artist_id = ats.artist_id")


def test_a_column_missing_from_a_with_query_is_named_as_such():
    from app.agents.graph import cte_hint
    hint = cte_hint(FAILED_SQL, {"artist_id"})
    assert "artist_top_songs (your WITH query) only outputs: song_name, play_count" in hint
    assert "ats.artist_id fails: add artist_id to artist_top_songs's SELECT list" in hint
    assert cte_hint(FAILED_SQL, {"song_name"}) == "" and cte_hint("SELECT 1", {"x"}) == ""


def test_leftover_references_and_answer_labels():
    from app.services.intent import unresolved_reference
    from app.services.memory import answer_labels
    assert unresolved_reference("Which artist has more albums and list out the top 5 famous songs from them?") == "them"
    assert unresolved_reference("Which customers are from that country?") == "that country"
    assert unresolved_reference("What are the top 5 songs by Iron Maiden?") is None
    one = _turn(1, columns=["name"], types=["text"], rows=[["Iron Maiden"]], row_count=1)
    assert answer_labels(one) == ["Iron Maiden"]
    assert answer_labels(_turn(2, columns=["artist_id", "name", "n"], types=["int", "text", "int"],
                               rows=[[90, "Iron Maiden", 21], [22, "Led Zeppelin", 14]])) == ["Iron Maiden", "Led Zeppelin"]
    assert answer_labels(_turn(3, rows=[[f"B{i}", i] for i in range(30)], row_count=30)) == []          # too many to be "them"
    assert answer_labels(_turn(4, columns=["n"], types=["int"], rows=[[408]], row_count=1)) == []        # nothing to name
    assert answer_labels(_turn(5, status="failed")) == []


async def test_a_rewrite_that_still_says_them_gets_the_earlier_values(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    first = await chat_turn(client, app, cid, "Revenue by country", h)
    names = [r[0] for r in first["rows"]]
    script.follow_up = {"thought": "About the countries.", "is_follow_up": True, "refers_to_turn": 1,
                        "standalone_question": "Which country has the most revenue and list the top products from them?"}
    b = await chat_turn(client, app, cid, "list the top products from them", h)
    assert b["standalone_question"].endswith(f"(“them” = {', '.join(names)}: the answer to turn 1)")
    agent = " ".join(m["content"] for m in app.state.runner.deps.sql_llm.calls[-2]["messages"])
    assert f"“them” = {names[0]}" in agent


async def test_an_unchanged_rewrite_without_a_reference_is_a_new_question(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    await chat_turn(client, app, cid, "How many invoices were there in 2011?", h)
    script.follow_up = {"thought": "Maybe related.", "is_follow_up": True, "refers_to_turn": 1,
                        "standalone_question": "Which shipper carried the most orders?"}
    b = await chat_turn(client, app, cid, "Which shipper carried the most orders?", h)
    assert b["kind"] == "question" and b["context_turns"] == []
    agent = " ".join(m["content"] for m in app.state.runner.deps.sql_llm.calls[-2]["messages"])
    assert "Earlier in this chat" not in agent


async def test_repeated_rows_get_one_chance_to_be_made_distinct(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    repeated = "SELECT c.name FROM retail.invoices i JOIN retail.countries c ON c.country_id = i.country_id"
    distinct = "SELECT DISTINCT c.name FROM retail.invoices i JOIN retail.countries c ON c.country_id = i.country_id"
    script.queue = [step(sql=repeated), step(sql=distinct)]
    a = await chat_turn(client, app, cid, "Which countries have invoices?", h)
    assert a["steps"][0]["status"] == "warning" and "repeats rows: 5 rows but only 3 distinct" in a["steps"][0]["observation"]
    assert a["status"] == "completed" and sorted(r[0] for r in a["rows"]) == ["France", "Germany", "United Kingdom"]


def test_the_fallback_summary_states_the_values():
    from app.services.summary_guard import compute_facts, fallback_summary
    assert fallback_summary("which artist have more albums?", compute_facts(["name"], ["text"], [["Iron Maiden"]]),
                            ["name"], ["text"], [["Iron Maiden"]]) == "Iron Maiden."
    rows = [["Iron Maiden", 21], ["Led Zeppelin", 14]]
    s = fallback_summary("top 2", compute_facts(["name", "albums"], ["text", "int"], rows), ["name", "albums"], ["text", "int"], rows)
    assert s.startswith("Iron Maiden, Led Zeppelin (2 rows).") and "Highest albums: 21 (Iron Maiden)" in s


# ---------------------------------------------------------------- second eval round: loops, false absences, garbled names
def test_a_column_read_through_the_wrong_alias_is_repaired(app):
    from app.agents.graph import fix_qualifiers
    cat = app.state.runner.deps.catalog
    join = "FROM retail.customers AS c JOIN retail.countries AS co ON c.country_id = co.country_id WHERE c.customer_id = 100"
    fixed, fixes = fix_qualifiers(f"SELECT c.name {join}", cat)
    assert fixes == ["c.name -> co.name"] and fixed.startswith("SELECT co.name FROM")
    fixed, fixes = fix_qualifiers(f"SELECT countries.name {join}", cat)          # the table's own name although it was aliased
    assert fixes == ["countries.name -> co.name"]
    assert fix_qualifiers(f"SELECT c.nonexistent {join}", cat) == (f"SELECT c.nonexistent {join}", [])   # nowhere: no guess
    assert fix_qualifiers(f"SELECT co.name {join}", cat)[1] == []


async def test_the_repair_runs_instead_of_a_rejection(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    script.queue = [step(sql="SELECT c.name FROM retail.customers AS c JOIN retail.countries AS co ON c.country_id = co.country_id "
                             "WHERE c.customer_id = 200")]
    a = await chat_turn(client, app, cid, "Which country is customer 200 from?", h)
    assert a["status"] == "completed" and a["rows"] == [["Germany"]]
    assert a["steps"][0]["observation"].startswith("Auto-corrected the column reference (c.name -> co.name)")


async def test_not_in_data_is_refused_once_when_no_query_has_run(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    good = "SELECT co.name FROM retail.customers AS c JOIN retail.countries AS co ON c.country_id = co.country_id WHERE c.customer_id = 300"
    script.queue = [step(sql="SELECT c.nonexistent FROM retail.customers AS c"),
                    step(action="not_in_data", message="Customer 300 does not exist."), step(sql=good)]
    a = await chat_turn(client, app, cid, "Which country is customer 300 from?", h)
    assert a["steps"][1]["status"] == "failed" and "no query has run successfully yet" in a["steps"][1]["observation"]
    assert a["status"] == "completed" and a["rows"] == [["France"]]


def test_garbled_names_are_put_back_from_the_earlier_answer():
    from app.services.memory import repair_names
    helena = {"status": "completed", "rows": [["Helena", "Holý", 49.62]]}
    assert repair_names("Which country is Helena Holod from?", helena) == "Which country is Helena Holý from?"
    assert repair_names("Which country is Helena Holý from?", helena) == "Which country is Helena Holý from?"
    assert repair_names("Which country is Helena from?", helena) == "Which country is Helena from?"
    albums = {"status": "completed", "rows": [["Battlestar Galactica, Season 3"], ["Lost, Season 3"], ["Battlestar Galactica (Classic)"]]}
    q = "Who are the artists of the albums 'Battlestar Galactica (Classic)', 'Lost', and 'Battlestar Galactica, Season 3'?"
    assert repair_names(q, albums) == ("Who are the artists of the albums 'Battlestar Galactica (Classic)', 'Lost, Season 3', and "
                                       "'Battlestar Galactica, Season 3'?")
    assert repair_names("Albums by 'Battlestar'?", albums) == "Albums by 'Battlestar'?"     # two albums start so: no guess
    assert repair_names("What is Jane Peacock's job title?", {"status": "completed", "rows": [["Jane", "Peacock", 21]]}) \
        == "What is Jane Peacock's job title?"


def test_top_n_of_them_is_not_an_unresolved_reference():
    from app.services.intent import unresolved_reference
    assert unresolved_reference("List out the top 5 of them") is None
    assert unresolved_reference("What are the top 5 songs from them?") == "them"


def test_a_join_condition_is_never_repaired(app):
    from app.agents.graph import fix_qualifiers
    sql = "SELECT SUM(s.line_total) FROM retail.sales s JOIN retail.countries c ON s.country_id = c.country_id"
    assert fix_qualifiers(sql, app.state.runner.deps.catalog) == (sql, [])
