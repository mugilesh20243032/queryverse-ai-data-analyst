"""Does the SQL mean what was asked, and does the agent ask when it can't tell?

From the reported Formula 1 chat: "top three champions" joined drivers.driver_id = constructors.constructor_id and showed
team names (McLaren, Prost, Renault) with every check green; "i meant drivers not a team" re-ran the same query; and
"list out all the drivers name" was rewritten as "... drivers in the top three overall?"."""
import httpx
import pytest

from app.main import Overrides, create_app
from app.services.intent import correction, full_request
from app.services.memory import _outcome
from app.services.schema_inspector import Catalog, Column, Table
from app.services.sql_meaning import bad_joins, describe_sql, entity_of, is_trivial, same_query
from app.shared.llm import FakeLLM

from .conftest import GOOD_SQL, H, chat_turn, login, step


def cols(*names: str) -> list[Column]:
    return [Column(n, "integer" if n.endswith("id") else "text", True, f"{n} of the row") for n in names]


F1 = Catalog("f1", {
    "drivers": Table("drivers", "table", None, 840, cols("driver_id", "forename", "surname"), [], ["driver_id"]),
    "constructors": Table("constructors", "table", None, 208, cols("constructor_id", "name"), [], ["constructor_id"]),
    "results": Table("results", "table", None, 23_000, cols("result_id", "driver_id", "constructor_id", "points"),
                     ["driver_id -> drivers.driver_id", "constructor_id -> constructors.constructor_id"], ["result_id"]),
    "qualifying": Table("qualifying", "table", None, 7_000, cols("qualify_id", "driver_id", "constructor_id"),
                        ["driver_id -> drivers.driver_id", "constructor_id -> constructors.constructor_id"], ["qualify_id"]),
})
REPORTED = ("WITH top_drivers AS (SELECT driver_id, SUM(points) AS total_points FROM f1.results GROUP BY driver_id "
            "ORDER BY total_points DESC LIMIT 3) SELECT T2.name, T3.total_points FROM f1.drivers AS T1 "
            "INNER JOIN f1.constructors AS T2 ON T1.driver_id = T2.constructor_id "
            "INNER JOIN top_drivers AS T3 ON T1.driver_id = T3.driver_id ORDER BY T3.total_points DESC LIMIT 500")


# ------------------------------------------------------------------ joins
def test_the_reported_join_of_a_driver_id_to_a_team_id_is_caught():
    [b] = bad_joins(REPORTED, F1)
    assert (b.left, b.right, b.left_entity, b.right_entity) == ("drivers.driver_id", "constructors.constructor_id", "drivers", "constructors")
    assert "different things" in b.message()
    assert "qualifying or results" in b.hint()                     # the real ways to connect them


@pytest.mark.parametrize("sql", [
    "SELECT d.surname FROM f1.results r JOIN f1.drivers d ON d.driver_id = r.driver_id",                  # a declared reference
    "SELECT COUNT(*) FROM f1.results r JOIN f1.qualifying q ON q.driver_id = r.driver_id",                # siblings: same driver
    "SELECT a.surname FROM f1.drivers a JOIN f1.drivers b ON a.driver_id = b.driver_id",                  # a self-join
    "SELECT d.surname FROM f1.drivers d JOIN f1.constructors c ON c.name = d.surname",                    # not key columns
    "SELECT d.surname FROM f1.drivers d, f1.results r WHERE r.driver_id = d.driver_id",                   # old-style join
])
def test_real_or_unknown_joins_are_left_alone(sql):
    assert bad_joins(sql, F1) == []


def test_old_style_joins_of_different_things_are_caught_too():
    assert bad_joins("SELECT c.name FROM f1.drivers d, f1.constructors c WHERE d.driver_id = c.constructor_id", F1)


def test_a_dataset_without_declared_keys_is_never_flagged():
    bare = Catalog("x", {t: Table(t, "table", None, 1, v.columns) for t, v in F1.tables.items()})
    assert bad_joins(REPORTED.replace("f1.", "x."), bare) == []


def test_what_a_column_identifies_comes_from_the_keys():
    assert entity_of(F1, "results", "driver_id") == "drivers"           # a reference
    assert entity_of(F1, "drivers", "driver_id") == "drivers"           # its own key
    assert entity_of(F1, "results", "points") is None


# ------------------------------------------------------------------ description
def test_the_description_says_what_the_query_returns_not_what_it_meant():
    text = describe_sql(REPORTED, F1, max_rows=500)
    assert "Returns: constructors.name (name of the row); T3.total_points" in text     # team names, from the real table
    assert "NOT A REAL RELATIONSHIP" in text
    assert "Keeps the first 3 rows" in text                                             # the user's top three...
    assert "Keeps the first 500 rows" not in text                                       # ...not the validator's row cap
    assert text.startswith('Step "top_drivers":') and "From: f1.drivers AS T1" in text


def test_filters_grouping_and_order_are_described():
    text = describe_sql("SELECT d.surname, SUM(r.points) AS pts FROM f1.results r JOIN f1.drivers d ON d.driver_id = r.driver_id "
                        "WHERE r.points > 0 GROUP BY d.surname HAVING SUM(r.points) > 10 ORDER BY pts DESC", F1)
    assert "Keeps only rows where: results.points > 0" in text and "One row per: drivers.surname" in text
    assert "Keeps only groups where" in text and "Sorted by: pts DESC" in text and "NOT A REAL" not in text
    assert describe_sql("SELEC nonsense", F1) == ""


def test_trivial_queries_and_repeats():
    assert is_trivial("SELECT forename, surname FROM f1.drivers ORDER BY surname")
    assert not is_trivial("SELECT COUNT(*) FROM f1.drivers") and not is_trivial(REPORTED)
    assert same_query(REPORTED, REPORTED.replace(" LIMIT 500", "").replace("f1.", "").replace("INNER JOIN", "inner join"))
    assert not same_query(REPORTED, REPORTED.replace("LIMIT 3", "LIMIT 5")) and not same_query(None, REPORTED)


# ------------------------------------------------------------------ corrections and memory
def test_a_correction_keeps_the_users_own_request():
    assert correction("i mean list out all the drivers name") == "list out all the drivers name"
    assert full_request("list out all the drivers name")
    assert correction("i meant drivers not a team") == "drivers not a team" and not full_request("drivers not a team")
    assert correction("that's wrong, show all teams") == "show all teams"
    assert correction("i meantime") is None and correction("list the drivers") is None


def test_a_question_the_agent_asked_is_remembered_as_a_question():
    c = {"status": "needs_clarification", "error_code": "ask_user", "error": "Titles or points?", "suggestions": ["By titles", "By points"]}
    assert _outcome(c) == "the assistant asked the user: Titles or points? Options: By titles | By points"
    assert _outcome({**c, "error_code": "not_in_data"}).startswith("not answerable")


# ------------------------------------------------------------------ the agent
@pytest.fixture
async def checked(settings, script):
    """The app with the meaning check on (the other tests run without it)."""
    fake = FakeLLM(script)
    a = create_app(settings.model_copy(update={"meaning_check": True}), Overrides(llm=fake, sql_llm=fake, init_db=False))
    async with a.router.lifespan_context(a):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=a), base_url="http://test") as c:
            yield a, c


async def ask_in(c, a, question: str, **body) -> dict:
    r = await c.post("/api/v1/analytics/questions", json={"question": question, **body}, headers=H)
    assert r.status_code == 202, r.text
    for ws in a.state.workspaces.values():
        await ws.runner.wait_idle()
    return (await c.get(f"/api/v1/analytics/questions/{r.json()['id']}", headers=H)).json()


AMBIGUOUS = {"thought": "Two meanings.", "verdict": "ambiguous", "problem": "best could mean revenue or orders",
             "question_for_user": "Best by revenue or by number of orders?",
             "readings": ["Which countries have the most revenue?", "Which countries have the most orders?"]}
MISMATCH = {"thought": "Other question.", "verdict": "mismatch", "problem": "It totals revenue, the question asks for orders.",
            "fix_hint": "Count the invoices.", "readings": []}


async def test_a_question_with_two_meanings_is_put_to_the_user_with_the_best_guess(checked, script):
    a, c = checked
    script.meaning = AMBIGUOUS
    e = await ask_in(c, a, "Which countries are best?")
    assert e["status"] == "needs_clarification" and e["error_code"] == "ask_user" and e["answer_type"] == "ask_user"
    assert e["error"] == "Best by revenue or by number of orders?"
    assert e["suggestions"] == AMBIGUOUS["readings"]                      # the most likely meaning first
    assert e["rows"] and e["sql"]                                          # the best guess stays visible
    assert "Returns:" in e["explanation"]                                  # what the SQL does, built from the SQL


async def test_a_mismatch_gets_one_repair_then_answers(checked, script):
    a, c = checked
    script.meaning = [MISMATCH, {"thought": "Fine now.", "verdict": "matches"}]
    script.queue = [step(sql=GOOD_SQL), step(sql="SELECT country, COUNT(DISTINCT invoice_no) AS orders FROM sales GROUP BY country ORDER BY 2 DESC")]
    e = await ask_in(c, a, "How many orders per country?")
    assert e["status"] == "completed" and "orders" in e["columns"]
    warned = [s for s in e["steps"] if s["status"] == "warning"]
    assert warned and "doesn't answer the question" in warned[0]["observation"] and "Count the invoices." in warned[0]["observation"]


async def test_a_mismatch_that_stays_is_answered_with_a_plain_notice_when_there_is_nothing_to_offer(checked, script):
    a, c = checked
    script.meaning = MISMATCH
    script.queue = [step(sql=GOOD_SQL), step(sql=GOOD_SQL + " LIMIT 10")]
    e = await ask_in(c, a, "How many orders per country?")
    assert e["status"] == "completed" and "may not match your question" in e["notice"]


async def test_a_mismatch_that_stays_with_two_readings_asks_the_user(checked, script):
    a, c = checked
    script.meaning = [MISMATCH, {**MISMATCH, "readings": ["Orders per country?", "Revenue per country?"]}]
    script.queue = [step(sql=GOOD_SQL), step(sql=GOOD_SQL + " LIMIT 10")]
    e = await ask_in(c, a, "How many orders per country?")
    assert e["status"] == "needs_clarification" and e["error_code"] == "ask_user"
    assert e["suggestions"] == ["Orders per country?", "Revenue per country?"] and "not sure" in e["error"]


async def test_trivial_queries_skip_the_check(checked, script):
    a, c = checked
    script.meaning = AMBIGUOUS
    script.queue = [step(sql="SELECT name FROM retail.countries ORDER BY name")]
    e = await ask_in(c, a, "List the countries")
    assert e["status"] == "completed" and "MeaningCheck" not in script.calls


async def test_picking_an_option_answers_it_and_never_asks_again(checked, script):
    a, c = checked
    h = await login(c)
    cid = (await c.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    script.meaning = AMBIGUOUS
    first = await chat_turn(c, a, cid, "Which countries are best?", h)
    assert first["error_code"] == "ask_user"
    calls = len(script.calls)
    e = await chat_turn(c, a, cid, AMBIGUOUS["readings"][1], h)           # a click on "most orders"
    assert e["status"] == "completed"                                      # ambiguous again, but the user has chosen
    assert e["standalone_question"] in (None, AMBIGUOUS["readings"][1]) and e["context_turns"] == [first["turn"]]
    assert "FollowUp" not in script.calls[calls:]                          # the option is a complete question: no rewrite


async def test_a_typed_reply_is_rewritten_as_the_chosen_meaning(checked, script):
    a, c = checked
    h = await login(c)
    cid = (await c.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    script.meaning = AMBIGUOUS
    await chat_turn(c, a, cid, "Which countries are best?", h)
    script.follow_up = {"thought": "Chose orders.", "is_follow_up": True, "refers_to_turn": 1,
                        "standalone_question": "Which countries have the most orders?"}
    e = await chat_turn(c, a, cid, "orders", h)
    assert e["status"] == "completed" and e["standalone_question"] == "Which countries have the most orders?"
    prompt = next(p for p in reversed(script.prompts) if "New message" in p)
    assert "the assistant asked the user: Best by revenue or by number of orders?" in prompt
    assert "replies to the question the assistant asked in turn 1" in prompt


async def test_a_complete_message_tied_to_an_earlier_turn_by_the_model_is_asked(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    await chat_turn(client, app, cid, "Revenue by country", h)
    script.follow_up = {"thought": "About the earlier answer.", "is_follow_up": True, "refers_to_turn": 1,
                        "standalone_question": "List all the countries in the top revenue result."}
    e = await chat_turn(client, app, cid, "list out all the countries", h)
    assert e["status"] == "needs_clarification" and e["error_code"] == "ask_user"
    assert e["suggestions"] == ["List out all the countries", "List all the countries in the top revenue result."]
    script.queue = [step(sql="SELECT name FROM retail.countries ORDER BY name")]
    e = await chat_turn(client, app, cid, "List out all the countries", h)       # the first chip: as typed
    assert e["status"] == "completed" and e["row_count"] >= 2


async def test_i_mean_with_a_whole_request_is_that_request(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    await chat_turn(client, app, cid, "Revenue by country", h)
    calls = len(script.calls)
    script.queue = [step(sql="SELECT name FROM retail.countries ORDER BY name")]
    e = await chat_turn(client, app, cid, "i mean list out all the countries", h)
    assert e["standalone_question"] == "List out all the countries" and e["status"] == "completed"
    assert "FollowUp" not in script.calls[calls:]                               # not re-tied to the previous question


async def test_a_correction_never_reruns_the_query_the_user_rejected(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    await chat_turn(client, app, cid, "Revenue by country", h)
    script.follow_up = {"thought": "Per customer instead.", "is_follow_up": True, "refers_to_turn": 1,
                        "standalone_question": "What is the revenue per customer?"}
    other = "SELECT customer_id, ROUND(SUM(line_total), 2) AS revenue_gbp FROM sales GROUP BY customer_id ORDER BY 2 DESC"
    script.queue = [step(sql=GOOD_SQL), step(sql=other)]
    e = await chat_turn(client, app, cid, "i meant per customer", h)
    assert e["status"] == "completed" and "customer_id" in e["columns"]
    assert e["attempts"][0]["rule"] == "same_as_rejected"
    assert "the user just said was wrong" in e["steps"][0]["observation"]


async def test_a_join_of_two_different_ids_gets_a_warning_and_a_repair(client, app, script):
    sql = "SELECT p.name, t.name AS team FROM players p LEFT JOIN teams t ON p.player_id = t.team_id"
    good = "SELECT p.name, t.name AS team FROM players p JOIN teams t ON t.team_id = p.team_id ORDER BY p.name"
    script.queue = [step(sql=sql), step(sql=good)]
    e = await ask_in(client, app, "Which team does each player play for?", dataset="mini")
    assert e["status"] == "completed" and e["rows"][0] == ["Ada", "Reds"]
    warn = e["steps"][0]
    assert warn["status"] == "warning" and "players.player_id = teams.team_id" in warn["observation"]


# ------------------------------------------------------------------ the championship chat (2026-12-20)
def test_you_misunderstood_is_a_correction():
    assert correction("hey you misunderstood my query i asked based on the championship win") == "i asked based on the championship win"
    for m in ("wrong answer", "that's incorrect", "Sorry, you got it wrong", "not what i asked", "the answer is wrong", "ok wait, i meant teams"):
        assert correction(m) is not None, m
    for m in ("which orders have the wrong address", "ok list the drivers", "how many wrong answers are there", "no customers in france?",
              "hey show the drivers", "that is the question"):
        assert correction(m) is None, m


def test_they_inside_a_complete_sentence_is_not_a_reference():
    from app.services.intent import unresolved_reference
    assert unresolved_reference("List the top 10 drivers who have won the championship and how many titles they have won") is None
    assert unresolved_reference("Show customers with their orders") is None
    assert unresolved_reference("Which teams did they drive for?") == "they"
    assert unresolved_reference("List the songs and who wrote them") == "them"


def test_answer_labels_join_first_and_last_names():
    from app.services.memory import answer_labels
    c = {"status": "completed", "columns": ["forename", "surname", "titles"], "types": ["text", "text", "int"],
         "rows": [["Alain", "Prost", 4], ["Ayrton", "Senna", 3]], "row_count": 2}
    assert answer_labels(c) == ["Alain Prost", "Ayrton Senna"]


async def test_a_complete_question_unrelated_to_the_turn_is_not_asked_about(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    await chat_turn(client, app, cid, "Revenue by country", h)
    script.follow_up = {"thought": "Uses turn 1.", "is_follow_up": True, "refers_to_turn": 1,
                        "standalone_question": "How many products were sold in those countries?"}
    script.queue = [step(sql="SELECT COUNT(*) AS n FROM retail.products")]
    e = await chat_turn(client, app, cid, "how many products are there?", h)
    assert e["status"] == "completed" and e["kind"] == "question" and e["context_turns"] == []


async def test_you_misunderstood_never_reruns_the_rejected_query(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    script.queue = [step(sql=GOOD_SQL)]
    await chat_turn(client, app, cid, "Revenue by country", h)
    script.follow_up = {"thought": "", "is_follow_up": True, "refers_to_turn": 1, "standalone_question": "How many orders per country?"}
    script.queue = [step(sql=GOOD_SQL), step(sql=GOOD_SQL + " LIMIT 10")]
    e = await chat_turn(client, app, cid, "hey you misunderstood my query, orders not money", h)
    assert e["attempts"][0]["rule"] == "same_as_rejected" and e["status"] == "completed"
    assert any("orders not money" in p for p in script.prompts[-4:])                 # the agent sees the user's own words


def test_a_driver_id_is_not_an_answer_when_the_table_has_a_surname():
    from types import SimpleNamespace as N

    from app.agents.graph import ids_only
    cat = N(tables={"drivers": N(kind="table", columns=[N(name="driver_id"), N(name="forename"), N(name="surname")])})
    assert ids_only("Which driver has won the most races?", ["driver_id", "race_wins"], ["int", "int"], cat) == ["driver_id"]
    assert ids_only("How many wins per driver?", ["driver_id", "race_wins"], ["int", "int"], cat) == ["driver_id"]
    from app.agents.graph import name_hint
    cat.tables["drivers"].name = "drivers"
    assert name_hint("driver_id", cat) == "Join drivers on driver_id and also return drivers.forename, drivers.surname."


def test_a_group_without_a_label_is_not_an_empty_filter():
    from app.services.investigation import check_result
    q = "SELECT customer_id, SUM(line_total) AS spent FROM retail.sales GROUP BY customer_id ORDER BY spent DESC LIMIT 1"
    checks = check_result(q, ["customer_id", "spent"], ["int", "numeric"], [[None, 1500.0]], "Which customer spent the most?")
    assert [(c.code, c.severity) for c in checks] == [("guest_customers", "warning")] and "IS NOT NULL" in checks[0].hint
    q = "SELECT composer, COUNT(*) AS n FROM chinook.track GROUP BY composer ORDER BY n DESC LIMIT 1"
    assert [c.code for c in check_result(q, ["composer", "n"], ["text", "int"], [[None, 977]])] == ["null_group"]
    q = "SELECT SUM(a) AS a, COUNT(*) AS n FROM t GROUP BY b"
    assert [c.code for c in check_result(q, ["a", "n"], ["int", "int"], [[None, 3]])] == ["null_result"]


def test_creative_requests_are_not_data_questions():
    from app.services.intent import creative_request
    assert creative_request("Write a haiku about autumn leaves.") and creative_request("please tell me a funny joke")
    assert not creative_request("Tell me the top song") and not creative_request("Which artist wrote a song called One?")
    assert not creative_request("create a chart of songs by genre")


async def test_a_repeated_query_gets_a_warmer_next_try(client, app, script):
    # seen live: at temperature 0 the model resent the same rejected query 13 times until the budget ended
    bad = "SELECT name FROM retail.invoices"
    script.queue = [step(sql=bad), step(sql=bad), step(sql=bad), step(sql=GOOD_SQL)]
    a = await ask_in(client, app, "Revenue by country please")
    assert a["status"] == "completed"
    assert [c["temperature"] for c in script.llm.calls if c["schema"] == "AgentStep"] == [None, None, 0.5, 0.8]
