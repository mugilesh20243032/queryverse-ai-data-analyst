"""Chat memory on LangGraph's checkpointer, and the reported superhero chat: "list them out" after a count pointed at an
older turn, "List the superheroes" was answered with COUNT(*), and "i mean their names" was refused as too vague."""
from langchain_core.messages import AIMessage, HumanMessage

from app.services.memory import content_words, memory_context

from .conftest import chat_turn, login, step

COUNT = "SELECT COUNT(*) AS countries FROM retail.countries"
NAMES = "SELECT name FROM retail.countries ORDER BY name"


def pair(turn: int, status: str = "completed") -> list:
    mem = {"turn": turn, "question": f"q{turn}", "understood": f"q{turn}", "status": status}
    return [HumanMessage(content=f"q{turn}"), AIMessage(content=f"a{turn}", additional_kwargs={"turn_memory": mem})]


def test_the_window_is_the_last_turns_of_the_thread():
    msgs = [m for t in range(1, 9) for m in pair(t, "rejected_unsafe" if t == 7 else "completed")]
    assert [c["turn"] for c in memory_context(msgs, turns=4)] == [5, 6, 8]       # last 4 exchanges; a blocked turn isn't recalled
    assert memory_context([]) == []


def test_a_bare_reference_names_nothing():
    assert content_words("list them out") == set() and content_words("i mean there names") == set()
    assert content_words("who are the customers in the first one?") == {"customers", "first"}


async def test_each_turn_is_appended_to_the_conversation_thread(client, app):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    await chat_turn(client, app, cid, "Revenue by country", h)
    await chat_turn(client, app, cid, "Revenue by country", h)
    runner = app.state.runner
    assert type(runner.memory).__name__ == "AsyncPostgresSaver"
    msgs = (await runner.graph.aget_state({"configurable": {"thread_id": cid}})).values["messages"]
    assert [type(m).__name__ for m in msgs] == ["HumanMessage", "AIMessage"] * 2
    assert msgs[1].additional_kwargs["turn_memory"]["turn"] == 1 and "France" in msgs[1].content
    assert [c["turn"] for c in await runner.recall(cid)] == [1, 2]
    assert (await client.delete(f"/api/v1/conversations/{cid}", headers=h)).status_code == 204
    assert not (await runner.graph.aget_state({"configurable": {"thread_id": cid}})).values.get("messages")


async def test_a_chat_without_a_thread_is_seeded_from_its_stored_turns(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    await chat_turn(client, app, cid, "Revenue by country", h)
    await app.state.runner.forget(cid)                       # e.g. a chat from before the checkpointer
    script.follow_up = {"thought": "About France.", "is_follow_up": True, "refers_to_turn": 1,
                        "standalone_question": "Which customers are in France?"}
    e = await chat_turn(client, app, cid, "who are its customers?", h)
    assert e["context_turns"] == [1]
    agent = " ".join(m["content"] for m in app.state.runner.deps.sql_llm.calls[-2]["messages"])
    assert "Earlier in this chat" in agent and "France | 51.0" in agent


async def test_list_them_out_means_the_latest_answer_not_an_older_one(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    await chat_turn(client, app, cid, "Revenue by country", h)
    script.follow_up = {"thought": "New.", "is_follow_up": False, "refers_to_turn": 0, "standalone_question": "x"}
    script.queue = [step(sql=COUNT)]
    await chat_turn(client, app, cid, "How many countries are there?", h)
    script.follow_up = [{"thought": "Lists turn 1.", "is_follow_up": True, "refers_to_turn": 1, "standalone_question": "List revenue by country."},
                        {"thought": "The countries counted.", "is_follow_up": True, "refers_to_turn": 2,
                         "standalone_question": "List the names of all countries."}]
    script.queue = [step(sql=NAMES)]
    e = await chat_turn(client, app, cid, "list them out", h)
    assert e["status"] == "completed" and e["context_turns"] == [2] and e["standalone_question"] == "List the names of all countries."
    retry = [p for p in script.prompts if "New message" in p][-1]
    assert "Turn 2:" in retry and "Turn 1:" not in retry           # the second rewrite sees only the latest turn
    assert e["row_count"] > 1


async def test_asking_again_redoes_the_turn_differently_instead_of_refusing(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    script.queue = [step(sql=COUNT)]
    await chat_turn(client, app, cid, "How many countries are there?", h)
    script.follow_up = {"thought": "Same question.", "is_follow_up": True, "refers_to_turn": 1,
                        "standalone_question": "How many countries are there?"}
    script.queue = [step(sql=NAMES)]
    e = await chat_turn(client, app, cid, "i mean there names", h)
    assert e["status"] == "completed" and e["answer_type"] == "answer" and e["row_count"] > 1
    agent = " ".join(m["content"] for m in app.state.runner.deps.sql_llm.calls[-2]["messages"])
    assert "already asked this in turn 1" in agent and "single count" in agent and COUNT in agent
    assert "the items themselves" in agent


async def test_a_count_is_not_accepted_when_the_question_asks_for_a_list(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    script.queue = [step(sql=COUNT), step(sql=NAMES)]
    e = await chat_turn(client, app, cid, "List the countries", h)
    assert e["status"] == "completed" and e["row_count"] > 1 and e["sql"].startswith("SELECT name")
    assert "asks to list the items" in e["steps"][0]["observation"]


async def test_asking_again_after_a_list_answers_again_and_is_never_missing_data(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    script.queue = [step(sql=NAMES)]
    await chat_turn(client, app, cid, "List the names of all countries.", h)
    script.follow_up = {"thought": "Same again.", "is_follow_up": True, "refers_to_turn": 1,
                        "standalone_question": "List the names of all countries."}
    script.queue = [step("not_in_data", message="Already answered; I should not run the same query again."), step(sql=NAMES)]
    e = await chat_turn(client, app, cid, "list them out", h)
    assert e["status"] == "completed" and e["row_count"] > 1
    assert e["steps"][0]["status"] == "failed" and "the data holds it" in e["steps"][0]["observation"]
    agent = " ".join(m["content"] for m in app.state.runner.deps.sql_llm.calls[-2]["messages"])
    assert "Answer it again from the data" in agent


async def test_a_cut_off_list_states_its_full_size(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    script.queue = [step(sql="SELECT name FROM retail.countries ORDER BY name LIMIT 2")]
    script.summary = {"summary": "Here are the countries.", "key_findings": []}
    e = await chat_turn(client, app, cid, "List the countries", h)
    n = e["row_count"]
    assert n == 2 and any(i["kind"] == "cut_off" for i in e["insights"])
    assert "Showing 2 of 3" in e["summary"] and "the row limit cut the list" in e["summary"]
