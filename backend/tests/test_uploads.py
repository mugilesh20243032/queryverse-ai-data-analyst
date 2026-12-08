"""Admin dataset uploads: CSV / Excel / SQLite -> a new read-only schema with verified keys, registered without a restart."""
import sqlite3
import tempfile
from pathlib import Path

from app.services import uploads
from app.services.importer import _kind, merge, sanitize, schema_id

from .conftest import H

TEAMS = b"team_id,Team Name,Founded\n1,Reds,1901-05-01\n2,Blues,1899-03-12\n"
PLAYERS = b"player_id,team_id,name,goals,active\n10,1,Ada,7,yes\n11,1,Bo,3,no\n12,2,Cy,5,yes\n"


async def _upload(client, title: str, files: list[tuple[str, bytes]], **form) -> dict:
    r = await client.post("/api/v1/datasets/upload", headers=H, data={"title": title, **form},
                          files=[("files", (name, data, "application/octet-stream")) for name, data in files])
    assert r.status_code == 202, r.text
    await uploads.wait_idle()
    return (await client.get(f"/api/v1/datasets/uploads/{r.json()['id']}", headers=H)).json()


def test_names_and_types():
    assert sanitize("Free Meal Count (K-12)") == "free_meal_count_k_12"
    assert sanitize("CustomerID") == "customer_id" and sanitize("2nd place") == "col_2nd_place" and sanitize("order") == "order_"
    assert schema_id("My League 2024!") == "u_my_league_2024"
    assert [_kind(v) for v in ("12", "1.5", "2024-01-02", "2024-01-02 10:00", "yes", "abc")] == \
        ["bigint", "numeric", "date", "timestamp", "boolean", "text"]
    assert merge("bigint", "numeric") == "numeric" and merge("date", "timestamp") == "timestamp" and merge("bigint", "text") == "text"


async def test_csv_upload_becomes_a_queryable_dataset_with_real_keys(client, app):
    ud = await _upload(client, "League", [("teams.csv", TEAMS), ("players.csv", PLAYERS)],
                       description="Football league", examples="Goals per team\nWho scored most?")
    assert ud["status"] == "ready", ud
    assert ud["summary"]["primary_keys"] == {"teams": ["team_id"], "players": ["player_id"]}
    assert ud["summary"]["foreign_keys"] == ["players.team_id -> teams.team_id"]          # verified against the data
    ds = {d["id"]: d for d in (await client.get("/api/v1/analytics/datasets", headers=H)).json()}
    assert "u_league" in ds and ds["u_league"]["examples"] == ["Goals per team", "Who scored most?"]
    tables = {t["name"]: t for t in (await client.get("/api/v1/analytics/schema", params={"dataset": "u_league"}, headers=H)).json()}
    cols = {c["name"]: c for c in tables["teams"]["columns"]}
    assert cols["team_name"]["description"] == "Original name: Team Name." and cols["founded"]["type"] == "date"
    assert {c["name"]: c["type"] for c in tables["players"]["columns"]}["active"] == "boolean"
    params = {"dataset": "u_league", "order_by": "goals", "desc": True}
    rows = (await client.get("/api/v1/analytics/tables/players/rows", params=params, headers=H)).json()
    assert rows["rows"][0][2] == "Ada" and rows["total"] == 3
    assert (await client.delete("/api/v1/datasets/u_league", headers=H)).status_code == 204
    assert "u_league" not in {d["id"] for d in (await client.get("/api/v1/analytics/datasets", headers=H)).json()}


async def test_sqlite_upload_keeps_declared_keys_that_the_data_satisfies(client):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "shop.sqlite"
        c = sqlite3.connect(path)
        c.executescript('CREATE TABLE "Customer" (Id INTEGER PRIMARY KEY, "Full Name" TEXT, Photo BLOB);'
                        'CREATE TABLE "Order" (OrderId INTEGER PRIMARY KEY, CustomerId INTEGER REFERENCES Customer(Id), Total REAL, Ordered TEXT);'
                        'INSERT INTO Customer VALUES (1, "Ann", x\'00\'), (2, "Ben", NULL);'
                        'INSERT INTO "Order" VALUES (10, 1, 9.5, "2024-02-01"), (11, 2, 3, "2024-02-03"), (12, 99, 1, "2024-02-04");')
        c.commit()
        c.close()
        ud = await _upload(client, "Shop", [("shop.sqlite", path.read_bytes())])
    assert ud["status"] == "ready", ud
    assert ud["summary"]["primary_keys"] == {"customer": ["id"], "order_": ["order_id"]}
    assert ud["summary"]["foreign_keys"] == []          # order 12 points at customer 99: the declared FK isn't true, so it isn't added
    tables = {t["name"]: t for t in (await client.get("/api/v1/analytics/schema", params={"dataset": "u_shop"}, headers=H)).json()}
    assert [c["name"] for c in tables["customer"]["columns"]] == ["id", "full_name"]        # the BLOB column is skipped
    assert {c["name"]: c["type"] for c in tables["order_"]["columns"]} == {"order_id": "bigint", "customer_id": "bigint",
                                                                           "total": "numeric", "ordered": "date"}
    assert (await client.delete("/api/v1/datasets/u_shop", headers=H)).status_code == 204


async def test_bad_uploads_fail_with_a_clear_message(client):
    exe = [("files", ("x.exe", b"MZ", "application/octet-stream"))]
    r = await client.post("/api/v1/datasets/upload", headers=H, data={"title": "Bad"}, files=exe)
    assert r.status_code == 422 and "unsupported type" in r.json()["error"]["message"]
    ud = await _upload(client, "Fake db", [("fake.db", b"not really sqlite at all")])
    assert ud["status"] == "failed" and "isn't a SQLite database" in ud["error"]
    ud = await _upload(client, "No header", [("empty.csv", b"\n\n")])
    assert ud["status"] == "failed" and "header" in ud["error"]
    assert (await client.delete("/api/v1/datasets/retail", headers=H)).status_code == 404      # built-in datasets can't be deleted
    assert (await client.post("/api/v1/datasets/upload", data={"title": "x"}, files=[("files", ("a.csv", b"a\n1", "text/csv"))])).status_code == 401
