"""Real Postgres (analyst_test: app tables as analyst_app, a miniature `retail` dataset readable only through analyst_ro),
scripted fake LLMs, no running model needed."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import httpx
import psycopg
import pytest
from psycopg import sql
from pydantic import SecretStr

from app.config import Settings
from app.db import session as dbs
from app.db.models import Base
from app.main import Overrides, create_app
from app.shared.llm import FakeLLM

sys.path.insert(0, str(Path(os.getenv("DATASETS_DIR", Path(__file__).resolve().parents[2] / "datasets"))))
from load_retail import COMMENTS, DDL, VIEW  # noqa: E402

APP_DB = os.getenv("TEST_DATABASE_URL", "postgresql+psycopg://analyst_app:analyst-dev@postgres:5432/analyst_test")
RO_DB = os.getenv("TEST_READONLY_DATABASE_URL", "postgresql://analyst_ro:analyst-ro-dev@postgres:5432/analyst_test")
KEY = "test-key"
H = {"x-api-key": KEY}

FIXTURE = """
INSERT INTO retail.countries (country_id, name) VALUES (1, 'United Kingdom'), (2, 'Germany'), (3, 'France');
INSERT INTO retail.customers VALUES (100, 1), (200, 2), (300, 3);
INSERT INTO retail.products VALUES ('A1', 'WHITE HANGING HEART T-LIGHT HOLDER', false), ('B2', 'REGENCY CAKESTAND 3 TIER', false),
  ('POST', 'POSTAGE', true);
INSERT INTO retail.invoices VALUES ('536365', '2011-01-05 08:26', 100, 1, false), ('536366', '2011-02-10 09:00', 200, 2, false),
  ('536367', '2011-02-11 10:00', 300, 3, false), ('C536368', '2011-02-12 11:00', 100, 1, true), ('536369', '2011-03-01 12:00', NULL, 1, false);
INSERT INTO retail.invoice_lines (invoice_no, stock_code, quantity, unit_price, line_total) VALUES
  ('536365', 'A1', 6, 2.55, 15.30), ('536365', 'B2', 2, 12.75, 25.50), ('536366', 'A1', 12, 2.55, 30.60),
  ('536366', 'POST', 1, 18.00, 18.00), ('536367', 'B2', 4, 12.75, 51.00), ('C536368', 'A1', -6, 2.55, -15.30),
  ('536369', 'A1', 3, 2.95, 8.85);
"""


def build_fixture_dataset() -> None:
    url = APP_DB.replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(url) as c:
        c.execute(DDL)
        c.execute(FIXTURE)
        c.execute(VIEW)
        for target, text in COMMENTS.items():
            kind = "COLUMN" if target.count(".") == 2 else ("VIEW" if target == "retail.sales" else "TABLE")
            c.execute(sql.SQL("COMMENT ON {} {} IS {}").format(sql.SQL(kind), sql.SQL(target), sql.Literal(text)))
        c.execute("GRANT SELECT ON retail.sales TO analyst_ro")
        # a second, tiny dataset to exercise multi-dataset routing
        c.execute("DROP SCHEMA IF EXISTS mini CASCADE; CREATE SCHEMA mini; "
                  "CREATE TABLE mini.teams (team_id int PRIMARY KEY, name text NOT NULL); "
                  "CREATE TABLE mini.players (player_id int PRIMARY KEY, team_id int REFERENCES mini.teams, name text, goals int); "
                  "INSERT INTO mini.teams VALUES (1, 'Reds'), (2, 'Blues'); "
                  "INSERT INTO mini.players VALUES (10, 1, 'Ada', 7), (11, 1, 'Bo', 3), (12, 2, 'Cy', 5); "
                  "GRANT USAGE ON SCHEMA mini TO analyst_ro; GRANT SELECT ON ALL TABLES IN SCHEMA mini TO analyst_ro")
        c.execute("ANALYZE")


GOOD_SQL = "SELECT country, ROUND(SUM(line_total), 2) AS revenue_gbp FROM sales GROUP BY country ORDER BY 2 DESC"


def step(action: str = "run_query", sql: str = "", thought: str = "I know the query.", **kw) -> dict:
    return {"thought": thought, "action": action, "sql": sql, "explanation": kw.pop("explanation", "Revenue per country."),
            "assumptions": kw.pop("assumptions", ["valid sales only"]), **kw}


class Script:
    """Scripted model. `queue` overrides agent steps in order; otherwise the question selects the behaviour."""

    def __init__(self):
        self.calls: list[str] = []
        self.llm: FakeLLM | None = None      # its .calls also record the temperature of each call
        self.queue: list[dict] = []
        self.follow_up: dict = {"thought": "It refines the previous question.", "is_follow_up": True, "standalone_question": ""}
        self.prompts: list[str] = []
        self.chart_pick: dict = {"thought": "Keep it.", "chart": "table", "reason": ""}
        self.summary: dict = {"summary": "Germany and France lead.", "key_findings": ["finding"]}
        self.plan: dict = {"thought": "", "angles": []}
        self.report: dict = {"headline": "", "findings": []}
        self.meaning: dict | list = {"thought": "It answers it.", "verdict": "matches"}   # a list: one verdict per call

    def __call__(self, messages, schema):
        self.calls.append(schema.__name__)
        text = " ".join(m["content"] for m in messages)
        self.prompts.append(text)
        q = re.search(r"<untrusted_question>\n(.*?)\n</untrusted_question>", text, re.S)
        question = (q.group(1) if q else "").lower()
        if schema.__name__ == "ResultSummary":
            return self.summary
        if schema.__name__ == "FollowUp":       # a list gives one rewrite per call (the last one repeats)
            if isinstance(self.follow_up, list):
                return self.follow_up.pop(0) if len(self.follow_up) > 1 else self.follow_up[0]
            return self.follow_up
        if schema.__name__ == "ChartPick":
            return self.chart_pick
        if schema.__name__ == "AnalysisPlan":
            return self.plan
        if schema.__name__ == "AnalysisReport":
            return self.report
        if schema.__name__ == "MeaningCheck":
            if isinstance(self.meaning, list):
                return self.meaning.pop(0) if len(self.meaning) > 1 else self.meaning[0]
            return self.meaning
        if self.queue:
            return self.queue.pop(0)
        if "poem" in question:
            return step("clarify", message="Ask about the retail data.", thought="This is not about the data.")
        if "drop" in question:
            return step(sql="DROP TABLE retail.sales")
        return step(sql=GOOD_SQL)


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings(database_url=SecretStr(APP_DB), readonly_database_url=SecretStr(RO_DB), api_key=SecretStr(KEY),
                    rate_limit_per_minute=10_000, log_json=False, query_timeout_ms=2000, langfuse_host=None,
                    admin_username="admin", admin_password=SecretStr("password"), max_agent_steps=8, max_query_attempts=4,
                    datasets="retail,mini,not_loaded_yet", chart_agent=False, meaning_check=False)


@pytest.fixture(scope="session", autouse=True)
async def database(settings):
    build_fixture_dataset()
    eng = dbs.init_engine(settings.database_url.get_secret_value(), pool_size=5)
    async with eng.begin() as c:
        await c.run_sync(Base.metadata.drop_all)
        await c.run_sync(Base.metadata.create_all)
    yield
    await dbs.dispose()


@pytest.fixture(autouse=True)
async def clean(database):
    from sqlalchemy import text
    async with dbs.get_engine().begin() as c:
        await c.execute(text("TRUNCATE analysis_events, analyses, conversations, auth_sessions, users, user_datasets RESTART IDENTITY CASCADE"))
    from app.services.auth import seed_admin
    await seed_admin("admin", "password")


@pytest.fixture
def script() -> Script:
    return Script()


@pytest.fixture
async def app(settings, script):
    fake = script.llm = FakeLLM(script)
    a = create_app(settings, Overrides(llm=fake, sql_llm=fake, init_db=False))
    async with a.router.lifespan_context(a):
        yield a


@pytest.fixture
async def client(app):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def ask(client, app, question: str) -> dict:
    r = await client.post("/api/v1/analytics/questions", json={"question": question}, headers=H)
    assert r.status_code == 202, r.text
    await app.state.runner.wait_idle()
    return (await client.get(f"/api/v1/analytics/questions/{r.json()['id']}", headers=H)).json()


async def login(client, username: str = "admin", password: str = "password") -> dict:
    """Signs the client in (cookie jar) and returns headers with the CSRF token for writes."""
    r = await client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"x-csrf-token": r.json()["csrf_token"]}


async def chat_turn(client, app, cid: str, question: str, headers: dict) -> dict:
    r = await client.post(f"/api/v1/conversations/{cid}/messages", json={"question": question}, headers=headers)
    assert r.status_code == 202, r.text
    await app.state.runner.wait_idle()
    return (await client.get(f"/api/v1/analytics/questions/{r.json()['id']}")).json()
