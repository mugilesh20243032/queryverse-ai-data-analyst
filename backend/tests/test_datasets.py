"""Several datasets side by side: each is its own schema, catalog, agent and prompt; the default stays retail."""
from .conftest import H, login, step


async def test_datasets_list_only_loaded_schemas(client):
    ds = {d["id"]: d for d in (await client.get("/api/v1/analytics/datasets", headers=H)).json()}
    assert set(ds) == {"retail", "mini"}                                  # not_loaded_yet has no tables: skipped
    assert ds["retail"]["default"] and ds["retail"]["currency"] == "GBP" and ds["retail"]["examples"]
    assert ds["mini"]["tables"] == 2 and ds["mini"]["relationships"] == 1 and ds["mini"]["rows"] >= 0


async def test_schema_rows_search_and_info_are_per_dataset(client):
    tables = {t["name"]: t for t in (await client.get("/api/v1/analytics/schema", params={"dataset": "mini"}, headers=H)).json()}
    assert set(tables) == {"teams", "players"} and tables["players"]["references"] == ["team_id -> teams.team_id"]
    assert tables["teams"]["primary_key"] == ["team_id"]
    r = (await client.get("/api/v1/analytics/tables/players/rows", params={"dataset": "mini"}, headers=H)).json()
    assert r["total"] == 3 and r["order_by"] == "player_id"
    assert (await client.get("/api/v1/analytics/tables/players/rows", headers=H)).status_code == 404      # not in retail
    hit = (await client.get("/api/v1/analytics/search", params={"value": "Blues", "dataset": "mini"}, headers=H)).json()
    assert hit["found"] and hit["hits"][0]["table"] == "teams"
    info = (await client.get("/api/v1/analytics/dataset", params={"dataset": "mini"}, headers=H)).json()
    assert set(info["tables"]) == {"players", "teams"} and info["examples"] == []
    assert (await client.get("/api/v1/analytics/schema", params={"dataset": "nope"}, headers=H)).status_code == 404


async def test_question_runs_against_the_named_dataset_with_its_catalog(client, app, script):
    sql = "SELECT t.name, SUM(p.goals) AS goals FROM players p JOIN teams t ON t.team_id = p.team_id GROUP BY t.name ORDER BY 2 DESC"
    script.queue = [step(sql=sql)]
    r = await client.post("/api/v1/analytics/questions", json={"question": "Goals per team", "dataset": "mini"}, headers=H)
    assert r.status_code == 202
    for ws in app.state.workspaces.values():
        await ws.runner.wait_idle()
    a = (await client.get(f"/api/v1/analytics/questions/{r.json()['id']}", headers=H)).json()
    assert a["status"] == "completed" and a["dataset"] == "mini" and a["rows"] == [["Reds", 10], ["Blues", 5]]
    assert "mini.players" in a["sql"]
    prompt = " ".join(m["content"] for m in app.state.runner.deps.sql_llm.calls[-2]["messages"])
    assert "mini.teams" in prompt and "retail.sales" not in prompt               # the mini catalog, not retail's
    assert (await client.post("/api/v1/analytics/questions", json={"question": "Goals", "dataset": "nope"}, headers=H)).status_code == 404
    page = (await client.get("/api/v1/analytics/history", params={"dataset": "mini"}, headers=H)).json()
    assert page["total"] == 1


async def test_conversation_is_bound_to_its_dataset(client, app, script):
    h = await login(client)
    c = (await client.post("/api/v1/conversations", json={"dataset": "mini"}, headers=h)).json()
    assert c["dataset"] == "mini"
    script.queue = [step(sql="SELECT name FROM teams ORDER BY name")]
    r = await client.post(f"/api/v1/conversations/{c['id']}/messages", json={"question": "List the teams"}, headers=h)
    await app.state.workspaces["mini"].runner.wait_idle()
    a = (await client.get(f"/api/v1/analytics/questions/{r.json()['id']}")).json()
    assert a["dataset"] == "mini" and a["rows"] == [["Blues"], ["Reds"]]
    listed = (await client.get("/api/v1/conversations")).json()["items"][0]
    assert listed["dataset"] == "mini"
    assert (await client.post("/api/v1/conversations", json={"dataset": "nope"}, headers=h)).status_code == 404


async def test_prompts_carry_each_datasets_own_notes(client, app, script):
    from app.agents.prompts import agent_messages
    retail = " ".join(m["content"] for m in agent_messages("q", "cat", "retail", "", [], title="UCI Online Retail", notes="- Money is GBP"))
    assert 'about the "UCI Online Retail" PostgreSQL database' in retail and "Money is GBP" in retail
    mini = " ".join(m["content"] for m in agent_messages("q", "cat", "mini", "", [], title="mini", notes=""))
    assert "GBP" not in mini and "- (none)" in mini
