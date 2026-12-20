"""Autonomous Data Analyst API. `create_app(settings, overrides)` lets tests inject fake LLMs."""
from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import text

from .agents.graph import Deps
from .agents.runner import AnalysisRunner
from .api.routes import auth_router, chat, datasets_router, router
from .config import Settings, get_settings
from .db.session import dispose, get_engine, init_engine
from .services import uploads
from .services.auth import seed_admin
from .services.data_tools import DataTools
from .services.query_executor import QueryError, QueryExecutor
from .services.schema_inspector import Catalog, inspect
from .services.workspaces import DatasetMeta, Workspace, meta_for
from .shared.api import create_app as base_app
from .shared.llm import LiteLLMClient, LLMClient, client_from_settings
from .shared.logging import get_logger

log = get_logger("main")


@dataclass
class Overrides:
    llm: LLMClient | None = None
    sql_llm: LLMClient | None = None
    init_db: bool = True


async def data_facts(ex: QueryExecutor, cat: Catalog) -> str:
    """Facts the agent should know up front (data period, exact country spellings). Computed from the live data."""
    from psycopg import sql
    facts = []
    try:
        for name, t in cat.tables.items():
            if t.kind != "table":
                continue
            for c in t.columns:
                if c.type.startswith("timestamp") or c.type == "date":
                    r = await ex.run(sql.SQL("SELECT min({c})::date, max({c})::date FROM {s}.{t}").format(
                        c=sql.Identifier(c.name), s=sql.Identifier(cat.schema), t=sql.Identifier(name)))
                    facts.append(f"{name}.{c.name} covers {r.rows[0][0]} to {r.rows[0][1]}")
        if "countries" in cat.tables:
            r = await ex.run(sql.SQL("SELECT name FROM {s}.countries ORDER BY name").format(s=sql.Identifier(cat.schema)), max_rows=100)
            facts.append("country names: " + ", ".join(str(x[0]) for x in r.rows))
    except QueryError:
        log.warning("data_facts_failed")
    return "\n".join(facts)


def create_app(settings: Settings | None = None, overrides: Overrides | None = None) -> FastAPI:
    s = settings or get_settings()
    o = overrides or Overrides()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if o.init_db:
            init_engine(s.database_url.get_secret_value())
        ro_pool = AsyncConnectionPool(s.readonly_database_url.get_secret_value(), min_size=1, max_size=5, open=False,
                                      kwargs={"application_name": "analyst-readonly"})
        await ro_pool.open(wait=True, timeout=30)
        # chat memory: LangGraph's Postgres checkpointer, one thread per conversation (tables created by setup())
        mem_pool = AsyncConnectionPool(s.database_url.get_secret_value().replace("+psycopg", ""), min_size=1, max_size=4, open=False,
                                       kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row,
                                               "application_name": "analyst-memory"})
        await mem_pool.open(wait=True, timeout=30)
        memory = AsyncPostgresSaver(mem_pool)  # type: ignore[arg-type]
        await memory.setup()
        base = client_from_settings(s)
        sql_llm = o.sql_llm or LiteLLMClient(model=s.sql_llm_model, base_url=s.llm_base_url, api_key=base.api_key,
                                             timeout_s=s.llm_timeout_s, temperature=0.0, max_validation_retries=1,
                                             max_tokens=s.llm_max_tokens, num_ctx=s.llm_num_ctx)
        executor = QueryExecutor(ro_pool, s.query_timeout_ms, s.max_rows)
        workspaces: dict[str, Workspace] = {}

        async def add_workspace(name: str, meta: DatasetMeta) -> Workspace | None:
            """Build (or rebuild) the catalog, tools and agent for one dataset schema; None if it has no tables."""
            catalog = await inspect(ro_pool, name)
            if not catalog.tables and name != s.data_schema:
                log.warning("dataset_not_loaded", schema=name)
                return None
            deps = Deps(llm=o.llm or base, sql_llm=sql_llm, executor=executor, catalog=catalog, max_repairs=s.max_repairs,
                        max_rows=s.max_rows, max_steps=s.max_agent_steps, max_queries=s.max_query_attempts,
                        time_budget_s=s.agent_time_budget_s, data_facts=await data_facts(executor, catalog),
                        title=meta.title, notes=meta.notes, examples=list(meta.examples), chart_agent=s.chart_agent,
                        meaning_check=s.meaning_check)
            ws = Workspace(meta=meta, catalog=catalog, tools=DataTools(catalog, executor), runner=AnalysisRunner(deps, name, memory))
            workspaces[name] = ws
            return ws

        names = list(dict.fromkeys([s.data_schema, *(x.strip() for x in s.datasets.split(",") if x.strip())]))
        for name in names:
            await add_workspace(name, meta_for(name))
        for ud in await uploads.ready():                 # datasets admins uploaded earlier
            await add_workspace(ud.id, uploads.meta(ud))
        await uploads.fail_interrupted()
        app.state.add_workspace = add_workspace
        await seed_admin(s.admin_username, s.admin_password.get_secret_value())
        default = workspaces[s.data_schema]
        await default.runner.recover_interrupted()
        app.state.workspaces, app.state.default_dataset, app.state.ro_pool = workspaces, s.data_schema, ro_pool
        # the default dataset's objects stay reachable under their old names
        app.state.runner, app.state.catalog, app.state.tools = default.runner, default.catalog, default.tools
        yield
        for ws in workspaces.values():
            await ws.runner.wait_idle(timeout_s=10)
        await ro_pool.close()
        await mem_pool.close()
        if o.init_db:
            await dispose()

    app = base_app(s, title="Autonomous Data Analyst", version="0.1.0",
                   description="Natural-language questions -> validated, read-only SQL -> results, charts and explanations.",
                   body_limits={"/api/v1/datasets/upload": s.max_upload_bytes})
    app.router.lifespan_context = lifespan
    app.state.settings = s
    app.include_router(auth_router)
    app.include_router(router)
    app.include_router(chat)
    app.include_router(datasets_router)

    @app.get("/api/v1/health", tags=["meta"])
    async def health() -> dict[str, Any]:
        out: dict[str, Any] = {"models": {"reasoning": s.llm_model, "sql": s.sql_llm_model}, "tracing": s.tracing_enabled}
        try:
            async with get_engine().connect() as c:
                await c.execute(text("select 1"))
            out["database"] = "ok"
        except Exception:
            out["database"] = "down"
        out["dataset_loaded"] = bool(app.state.catalog.tables)
        out["datasets"] = sorted(app.state.workspaces)
        out["ok"] = out["database"] == "ok" and out["dataset_loaded"]
        return out

    return app


app = create_app()
