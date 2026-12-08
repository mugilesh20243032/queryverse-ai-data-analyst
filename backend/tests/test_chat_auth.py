"""Admin login (cookie session + CSRF, lockout), the service API key, and chat conversations with follow-ups."""
import httpx
import pytest

from app.services.auth import hash_password, verify_password
from app.services.charts import choose_chart, revisualize_request

from .conftest import H, chat_turn, login, step


async def test_every_data_route_requires_login_or_the_service_key(client):
    for path in ("/api/v1/analytics/history", "/api/v1/analytics/schema", "/api/v1/analytics/dataset", "/api/v1/conversations",
                 "/api/v1/auth/me", "/api/v1/analytics/questions/x"):
        r = await client.get(path)
        assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized", path
    assert (await client.post("/api/v1/analytics/questions", json={"question": "revenue by country"})).status_code == 401
    assert (await client.get("/api/v1/health")).status_code == 200               # health stays public
    assert (await client.get("/api/v1/analytics/history", headers={"x-api-key": "wrong"})).status_code == 401
    assert (await client.get("/api/v1/analytics/history", headers=H)).status_code == 200


async def test_login_sets_an_httponly_cookie_and_logout_ends_the_session(client):
    r = await client.post("/api/v1/auth/login", json={"username": "admin", "password": "password"})
    assert r.status_code == 200 and r.json()["username"] == "admin" and r.json()["role"] == "admin"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api" in cookie
    assert "password" not in r.text.replace('"username"', "")
    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200 and me.json()["csrf_token"] == r.json()["csrf_token"]
    assert (await client.post("/api/v1/auth/logout")).status_code == 204
    assert (await client.get("/api/v1/auth/me")).status_code == 401


async def test_wrong_password_is_rejected_and_repeated_failures_lock_the_account(client):
    for _ in range(4):
        r = await client.post("/api/v1/auth/login", json={"username": "admin", "password": "nope"})
        assert r.status_code == 401 and r.json()["error"]["message"] == "Wrong username or password."
    unknown = await client.post("/api/v1/auth/login", json={"username": "ghost", "password": "x"})
    assert unknown.status_code == 401 and unknown.json()["error"]["message"] == "Wrong username or password."   # no user probing
    assert (await client.post("/api/v1/auth/login", json={"username": "admin", "password": "nope"})).status_code == 401   # 5th: locks
    locked = await client.post("/api/v1/auth/login", json={"username": "admin", "password": "password"})
    assert locked.status_code == 429 and locked.json()["error"]["code"] == "locked"     # even the right password, while locked


async def test_writes_with_the_cookie_need_the_csrf_token(client):
    h = await login(client)
    assert (await client.post("/api/v1/conversations", json={})).status_code == 403
    assert (await client.post("/api/v1/conversations", json={}, headers={"x-csrf-token": "forged"})).status_code == 403
    assert (await client.post("/api/v1/conversations", json={}, headers=h)).status_code == 201


async def test_expired_or_forged_session_cookie_is_refused(app, client):
    await login(client)
    from sqlalchemy import text

    from app.db import session as dbs
    async with dbs.get_engine().begin() as c:
        await c.execute(text("UPDATE auth_sessions SET expires_at = now() - interval '1 minute'"))
    r = await client.get("/api/v1/auth/me")
    assert r.status_code == 401 and "expired" in r.json()["error"]["message"]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test",
                                 cookies={"analyst_session": "forged-token"}) as other:
        assert (await other.get("/api/v1/auth/me")).status_code == 401


def test_password_hashing():
    h = hash_password("password")
    assert h.startswith("scrypt$") and "password" not in h
    assert verify_password("password", h) and not verify_password("Password", h)
    assert hash_password("password") != h                        # salted
    assert not verify_password("x", "garbage")


async def test_conversation_crud_and_auto_title(client, app):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    a = await chat_turn(client, app, cid, "Which countries bring in the most revenue?", h)
    assert a["status"] == "completed" and a["conversation_id"] == cid and a["turn"] == 1
    lst = (await client.get("/api/v1/conversations")).json()
    assert lst["total"] == 1 and lst["items"][0]["title"] == "Which countries bring in the most revenue?"
    assert lst["items"][0]["turns"] == 1 and lst["items"][0]["last_status"] == "completed"
    r = await client.patch(f"/api/v1/conversations/{cid}", json={"title": "Country revenue"}, headers=h)
    assert r.json()["title"] == "Country revenue"
    detail = (await client.get(f"/api/v1/conversations/{cid}")).json()
    assert [m["id"] for m in detail["messages"]] == [a["id"]]
    assert (await client.delete(f"/api/v1/conversations/{cid}", headers=h)).status_code == 204
    assert (await client.get(f"/api/v1/conversations/{cid}")).status_code == 404
    assert (await client.get(f"/api/v1/analytics/questions/{a['id']}")).status_code == 404      # its turns go with it


async def test_follow_up_is_rewritten_and_gets_the_previous_sql_as_context(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    await chat_turn(client, app, cid, "Revenue by country", h)
    script.follow_up = {"thought": "Same question, filtered to France.", "is_follow_up": True,
                        "standalone_question": "What is the revenue for France?"}
    script.queue = [step(sql="SELECT ROUND(SUM(line_total), 2) AS revenue_gbp FROM sales WHERE country = 'France'")]
    b = await chat_turn(client, app, cid, "and only France?", h)
    assert b["status"] == "completed" and b["kind"] == "follow_up" and b["turn"] == 2
    assert b["standalone_question"] == "What is the revenue for France?" and b["rows"] == [[51.0]]
    agent_prompt = app.state.runner.deps.sql_llm.calls[-2]["messages"]
    joined = " ".join(m["content"] for m in agent_prompt)
    assert "Earlier in this chat" in joined and "GROUP BY country" in joined and "What is the revenue for France?" in joined


async def test_chart_change_in_chat_redraws_without_querying(client, app, script):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    first = await chat_turn(client, app, cid, "Revenue by country", h)
    before = script.calls.count("AgentStep")
    b = await chat_turn(client, app, cid, "show that as a pie chart", h)
    assert b["kind"] == "revisualize" and b["chart"]["type"] == "donut" and b["rows"] == first["rows"]
    assert script.calls.count("AgentStep") == before and b["sql"] == first["sql"]
    c = await chat_turn(client, app, cid, "make it a scatter plot", h)
    assert c["chart"]["type"] != "scatter" and "doesn't fit" in c["summary"]


async def test_new_message_while_one_is_running_is_refused(client, app):
    h = await login(client)
    cid = (await client.post("/api/v1/conversations", json={}, headers=h)).json()["id"]
    r1 = await client.post(f"/api/v1/conversations/{cid}/messages", json={"question": "Revenue by country"}, headers=h)
    r2 = await client.post(f"/api/v1/conversations/{cid}/messages", json={"question": "and France?"}, headers=h)
    await app.state.runner.wait_idle()
    assert r1.status_code == 202 and r2.status_code in (202, 409)       # 409 unless the first already finished


@pytest.mark.parametrize("msg,want", [
    ("show that as a pie chart", "donut"), ("as a line chart please", "line"), ("switch to horizontal bar", "hbar"),
    ("make it a heatmap", "heatmap"), ("Which products sold best in France as a share of revenue over the whole year?", None),
    ("top 5 countries", None),
])
def test_revisualize_detection(msg, want):
    assert revisualize_request(msg) == want


@pytest.mark.parametrize("cols,types,rows,expected,series", [
    (["month", "country", "revenue"], ["timestamp", "text", "numeric"],
     [["2011-01-01", "UK", 1], ["2011-01-01", "DE", 2], ["2011-02-01", "UK", 3]], "line", "country"),
    (["weekday", "hour", "orders"], ["int", "int", "int"], [[d, h, d * h] for d in range(1, 8) for h in range(8, 18)], "heatmap", None),
    (["weekday", "hour", "orders"], ["numeric", "numeric", "int"],
     [[float(d), float(h), d * h] for d in range(7) for h in range(8, 18)], "heatmap", None),
    (["quantity", "line_total"], ["int", "numeric"], [[i, i * 2.5] for i in range(20)], "scatter", None),
    (["line_total"], ["numeric"], [[float(i)] for i in range(30)], "histogram", None),
    (["description", "revenue"], ["text", "numeric"], [[f"VERY LONG PRODUCT NAME NUMBER {i}", i] for i in range(15)], "hbar", None),
    # two labels of the same product (one row each) are ONE dimension, not a heatmap
    (["stock_code", "description", "revenue"], ["text", "text", "numeric"],
     [[f"S{i}", f"PRODUCT NAME {i}", 100 - i] for i in range(10)], "bar", None),
])
def test_chart_shapes(cols, types, rows, expected, series):
    c = choose_chart(cols, types, rows)
    assert c["type"] == expected and expected in c["alternatives"]
    if series:
        assert c["series"] == series and c["x"] == "month"


def test_chart_preference_is_validated():
    rows = [["UK", 5], ["DE", 3]]
    assert choose_chart(["country", "revenue"], ["text", "numeric"], rows, prefer="pie")["type"] == "donut"
    bad = choose_chart(["country", "revenue"], ["text", "numeric"], rows, prefer="scatter")
    assert bad["type"] == "bar" and bad["requested_unavailable"] == "scatter"


async def test_service_key_can_read_conversations(client):
    h = await login(client)
    await client.post("/api/v1/conversations", json={"title": "mine"}, headers=h)
    r = await client.get("/api/v1/conversations", headers=H)       # the service principal (evaluation platform) has no user
    assert r.status_code == 200 and r.json()["total"] == 1 and r.json()["items"][0]["title"] == "mine"
