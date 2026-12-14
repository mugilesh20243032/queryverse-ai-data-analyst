from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Header, Query, Request, Response, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..agents.graph import NODES
from ..db.models import Analysis, Conversation, UserDataset
from ..db.session import get_session, session_scope
from ..schemas.api import (
    AnalysisOut,
    AnalysisSummary,
    ChartIn,
    ConversationDetail,
    ConversationIn,
    ConversationOut,
    FeedbackIn,
    LoginIn,
    MeOut,
    QuestionIn,
    SchemaTable,
    TableRows,
    UserDatasetOut,
    ValueHit,
    ValueSearch,
)
from ..services import auth, events, uploads
from ..services.charts import choose_chart, normalise_type
from ..services.data_tools import ToolError
from ..services.workspaces import Workspace, info
from ..shared.api import Page, PageParams, page_params, poll_stream
from ..shared.errors import AppError, NotFound
from ..shared.tracing import trace_url

TERMINAL = {"completed", "needs_clarification", "rejected_unsafe", "failed"}


def _ws(request: Request, dataset: str | None) -> Workspace:
    """The dataset a request is about; the default dataset when none is named."""
    key = dataset or request.app.state.default_dataset
    ws = request.app.state.workspaces.get(key)
    if ws is None:
        raise NotFound("Dataset", key)
    return ws

auth_router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"], dependencies=[Depends(auth.require_admin)])
chat = APIRouter(prefix="/api/v1/conversations", tags=["conversations"], dependencies=[Depends(auth.require_admin)])
datasets_router = APIRouter(prefix="/api/v1/datasets", tags=["datasets"], dependencies=[Depends(auth.require_admin)])


def _out(a: Analysis) -> AnalysisOut:
    o = AnalysisOut.model_validate(a)
    o.trace_url = trace_url(a.trace_id)
    return o


# ---------------------------------------------------------------- auth
@auth_router.post("/login", response_model=MeOut)
async def login(body: LoginIn, request: Request, response: Response, s: AsyncSession = Depends(get_session, scope="function")):
    st = request.app.state.settings
    token, sess, user = await auth.login(s, body.username.strip(), body.password, ttl_hours=st.session_ttl_hours,
                                         max_failures=st.login_max_failures, lockout_minutes=st.login_lockout_minutes)
    response.set_cookie(auth.COOKIE, token, max_age=st.session_ttl_hours * 3600, httponly=True, samesite="strict",
                        secure=st.cookie_secure, path="/api")
    return MeOut(username=user.username, role=user.role, csrf_token=sess.csrf_token)


@auth_router.post("/logout", status_code=204)
async def logout(request: Request, s: AsyncSession = Depends(get_session, scope="function")):
    await auth.logout(s, request.cookies.get(auth.COOKIE))
    r = Response(status_code=204)
    r.delete_cookie(auth.COOKIE, path="/api")
    return r


@auth_router.get("/me", response_model=MeOut)
async def me(p: auth.Principal = Depends(auth.require_admin)):
    return MeOut(username=p.username, role=p.role, csrf_token=p.csrf_token)


# ---------------------------------------------------------------- single questions (also used by the evaluation platform)
@router.post("/questions", status_code=202)
async def ask(body: QuestionIn, request: Request):
    return {"id": await _ws(request, body.dataset).runner.start(body.question, mode=body.mode)}


@router.get("/questions/{aid}", response_model=AnalysisOut)
async def get_analysis(aid: str, s: AsyncSession = Depends(get_session, scope="function")):
    a = await s.get(Analysis, aid)
    if a is None:
        raise NotFound("Analysis", aid)
    return _out(a)


@router.get("/questions/{aid}/events", response_class=StreamingResponse)
async def stream(aid: str, after: int = Query(0, ge=0), last_event_id: str | None = Header(default=None)):
    async with session_scope() as s:
        if await s.get(Analysis, aid) is None:
            raise NotFound("Analysis", aid)
    start = int(last_event_id) if last_event_id and last_event_id.isdigit() else after

    async def fetch(a: int):
        async with session_scope() as s:
            return await events.after(s, aid, a)

    async def done() -> bool:
        async with session_scope() as s:
            a = await s.get(Analysis, aid)
            return a is None or a.status in TERMINAL

    return StreamingResponse(poll_stream(fetch, done, start_after=start, interval_s=0.2), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/questions/{aid}/feedback", response_model=AnalysisOut)
async def feedback(aid: str, body: FeedbackIn, s: AsyncSession = Depends(get_session, scope="function")):
    a = await s.get(Analysis, aid, with_for_update=True)
    if a is None:
        raise NotFound("Analysis", aid)
    if a.status not in TERMINAL:
        raise AppError("conflict", "Feedback can be given once the analysis has finished", 409)
    a.feedback_rating, a.feedback_comment = body.rating, body.comment
    await s.flush()
    return _out(a)


@router.put("/questions/{aid}/chart", response_model=AnalysisOut)
async def set_chart(aid: str, body: ChartIn, s: AsyncSession = Depends(get_session, scope="function")):
    """Persist the chart type picked in the UI. Only types valid for the result's shape are accepted."""
    a = await s.get(Analysis, aid, with_for_update=True)
    if a is None:
        raise NotFound("Analysis", aid)
    if a.status != "completed":
        raise AppError("conflict", "Only a completed answer has a chart", 409)
    want = normalise_type(body.type)
    chart = choose_chart(a.columns, a.column_types, a.rows, a.question, prefer=want)
    if not want or chart.get("requested_unavailable") or chart["type"] != want:
        raise AppError("validation_error", f"A {body.type} chart doesn't fit this result. Available: {', '.join(chart['alternatives'])}", 422)
    a.chart = chart
    await s.flush()
    return _out(a)


@router.get("/history", response_model=Page[AnalysisSummary])
async def history(page: PageParams = Depends(page_params), s: AsyncSession = Depends(get_session, scope="function"),
                  status: str | None = None, q: str | None = Query(None, max_length=100),
                  since: datetime | None = None, until: datetime | None = None, order: Literal["asc", "desc"] = "desc",
                  dataset: str | None = Query(None, max_length=63)):
    stmt = select(Analysis)
    if dataset:
        stmt = stmt.where(Analysis.dataset == dataset)
    if status:
        stmt = stmt.where(Analysis.status.in_(status.split(",")))
    if q:
        stmt = stmt.where(Analysis.question.ilike(f"%{q.replace('%', r'\%').replace('_', r'\_')}%"))
    if since:
        stmt = stmt.where(Analysis.created_at >= since)
    if until:
        stmt = stmt.where(Analysis.created_at <= until)
    total = (await s.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    col = Analysis.created_at.asc() if order == "asc" else Analysis.created_at.desc()
    rows = (await s.execute(stmt.order_by(col).limit(page.limit).offset(page.offset))).scalars()
    return Page[AnalysisSummary](items=[AnalysisSummary.model_validate(r) for r in rows], total=total, limit=page.limit, offset=page.offset)


@router.get("/schema", response_model=list[SchemaTable])
async def schema(request: Request, dataset: str | None = Query(None, max_length=63)):
    cat = _ws(request, dataset).catalog
    return [SchemaTable(name=t.name, kind=t.kind, description=t.description, approx_rows=t.approx_rows,
                        columns=[c.__dict__ for c in t.columns], references=t.references, primary_key=t.primary_key)
            for t in cat.tables.values()]


@router.get("/tables/{name}/rows", response_model=TableRows)
async def table_rows(name: str, request: Request, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0, le=1_000_000),
                     order_by: str | None = Query(None, max_length=80), desc: bool = False,
                     filter_column: str | None = Query(None, max_length=80), filter_value: str | None = Query(None, max_length=200),
                     dataset: str | None = Query(None, max_length=63)):
    """Browse a table or view, read-only. Names must exist in the live catalog; values are bind parameters."""
    tools = _ws(request, dataset).tools
    try:
        r = await tools.rows(name, limit=limit, offset=offset, order_by=order_by, desc=desc, filter_column=filter_column, filter_value=filter_value)
    except ToolError as e:
        raise (NotFound("Table", name) if "Unknown table" in e.message else AppError("validation_error", e.message, 422)) from e
    return TableRows(**r)


@router.get("/search", response_model=ValueSearch)
async def search_value(request: Request, value: str = Query(..., min_length=1, max_length=100),
                       table: str | None = Query(None, max_length=80), column: str | None = Query(None, max_length=80),
                       dataset: str | None = Query(None, max_length=63)):
    """Which tables and columns contain this value? Same search the agent uses (exact, contains, all words, alias, initials)."""
    try:
        obs = await _ws(request, dataset).tools.find_value(value, table, column)
    except ToolError as e:
        raise AppError("validation_error", e.message, 422) from e
    d = obs.data
    return ValueSearch(value=d.get("value", value), found=bool(obs.found), match=d.get("match"), searched=d.get("searched", []),
                       tried=d.get("tried", []), hits=[ValueHit(**h) for h in d.get("hits", [])])


def _limits(st) -> dict:
    return {"max_rows": st.max_rows, "query_timeout_ms": st.query_timeout_ms, "max_repairs": st.max_query_attempts - 1,
            "max_agent_steps": st.max_agent_steps, "max_query_attempts": st.max_query_attempts, "time_budget_s": st.agent_time_budget_s}


@router.get("/dataset")
async def dataset(request: Request, dataset: str | None = Query(None, max_length=63)):
    ws = _ws(request, dataset)
    st = request.app.state.settings
    return info(ws.meta, {t.name: t.approx_rows for t in ws.catalog.tables.values()}, _limits(st),
                {"reasoning": st.llm_model, "sql": st.sql_llm_model}, [{"id": n, "label": label} for n, label in NODES])


@router.get("/datasets")
async def datasets(request: Request):
    """Every dataset this server can answer questions about (each one is a PostgreSQL schema, read-only)."""
    out = []
    for name, ws in request.app.state.workspaces.items():
        tables = ws.catalog.tables.values()
        out.append({"id": name, "title": ws.meta.title, "description": ws.meta.description, "license": ws.meta.license,
                    "source": ws.meta.source, "period": ws.meta.period, "currency": ws.meta.currency, "examples": ws.meta.examples,
                    "tables": sum(1 for t in tables if t.kind == "table"), "views": sum(1 for t in tables if t.kind == "view"),
                    "relationships": sum(len(t.references) for t in tables), "rows": sum(t.approx_rows for t in tables if t.kind == "table"),
                    "default": name == request.app.state.default_dataset})
    return out


# ---------------------------------------------------------------- chat conversations
def _owner_filter(stmt, p: auth.Principal):
    return stmt.where(Conversation.user_id == p.user_id) if p.kind == "user" else stmt


async def _conversation(s: AsyncSession, cid: str, p: auth.Principal) -> Conversation:
    c = await s.get(Conversation, cid)
    if c is None or (p.kind == "user" and c.user_id != p.user_id):
        raise NotFound("Conversation", cid)
    return c


@chat.get("", response_model=Page[ConversationOut])
async def list_conversations(request: Request, page: PageParams = Depends(page_params), q: str | None = Query(None, max_length=100),
                             s: AsyncSession = Depends(get_session, scope="function")):
    p: auth.Principal = request.state.principal
    stmt = _owner_filter(select(Conversation), p)
    if q:
        stmt = stmt.where(Conversation.title.ilike(f"%{q.replace('%', r'\%').replace('_', r'\_')}%"))
    total = (await s.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    convs = (await s.execute(stmt.order_by(Conversation.updated_at.desc()).limit(page.limit).offset(page.offset))).scalars().all()
    out = []
    for c in convs:
        turns, last = (await s.execute(select(func.count(Analysis.id), func.max(Analysis.turn)).where(Analysis.conversation_id == c.id))).one()
        status = (await s.execute(select(Analysis.status).where(Analysis.conversation_id == c.id, Analysis.turn == last))).scalar() if turns else None
        out.append(ConversationOut(id=c.id, dataset=c.dataset, title=c.title, created_at=c.created_at, updated_at=c.updated_at,
                                   turns=turns, last_status=status))
    return Page[ConversationOut](items=out, total=total, limit=page.limit, offset=page.offset)


@chat.post("", response_model=ConversationOut, status_code=201)
async def create_conversation(body: ConversationIn, request: Request, s: AsyncSession = Depends(get_session, scope="function")):
    p: auth.Principal = request.state.principal
    ws = _ws(request, body.dataset)
    c = Conversation(id=str(uuid.uuid4()), user_id=p.user_id, title=(body.title or "New chat").strip()[:120] or "New chat",
                     dataset=ws.meta.id)
    s.add(c)
    await s.flush()
    await s.refresh(c)
    return ConversationOut(id=c.id, dataset=c.dataset, title=c.title, created_at=c.created_at, updated_at=c.updated_at)


@chat.get("/{cid}", response_model=ConversationDetail)
async def get_conversation(cid: str, request: Request, s: AsyncSession = Depends(get_session, scope="function")):
    c = await _conversation(s, cid, request.state.principal)
    msgs = (await s.execute(select(Analysis).where(Analysis.conversation_id == cid).order_by(Analysis.turn))).scalars().all()
    return ConversationDetail(id=c.id, dataset=c.dataset, title=c.title, created_at=c.created_at, updated_at=c.updated_at, turns=len(msgs),
                              last_status=msgs[-1].status if msgs else None, messages=[_out(m) for m in msgs])


@chat.patch("/{cid}", response_model=ConversationOut)
async def rename_conversation(cid: str, body: ConversationIn, request: Request, s: AsyncSession = Depends(get_session, scope="function")):
    c = await _conversation(s, cid, request.state.principal)
    if not body.title or not body.title.strip():
        raise AppError("validation_error", "title is required", 422)
    c.title = body.title.strip()[:120]
    await s.flush()
    await s.refresh(c)
    return ConversationOut(id=c.id, dataset=c.dataset, title=c.title, created_at=c.created_at, updated_at=c.updated_at)


@chat.delete("/{cid}", status_code=204)
async def delete_conversation(cid: str, request: Request, s: AsyncSession = Depends(get_session, scope="function")):
    c = await _conversation(s, cid, request.state.principal)
    running = (await s.execute(select(func.count()).where(Analysis.conversation_id == cid, Analysis.status.in_(("queued", "running"))))).scalar_one()
    if running:
        raise AppError("conflict", "Wait for the running answer to finish before deleting this chat", 409)
    ws = request.app.state.workspaces.get(c.dataset)
    if ws is not None:
        await ws.runner.forget(cid)       # its memory thread goes with it
    await s.delete(c)
    return Response(status_code=204)


@chat.post("/{cid}/messages", status_code=202)
async def send_message(cid: str, body: QuestionIn, request: Request, s: AsyncSession = Depends(get_session, scope="function")):
    conv = await _conversation(s, cid, request.state.principal)
    ws = _ws(request, conv.dataset)
    running = (await s.execute(select(func.count()).where(Analysis.conversation_id == cid, Analysis.status.in_(("queued", "running"))))).scalar_one()
    if running:
        raise AppError("conflict", "The previous answer in this chat is still running", 409)
    await s.commit()      # release the read before the runner opens its own transaction
    return {"id": await ws.runner.start(body.question, conversation_id=cid, mode=body.mode)}


# ---------------------------------------------------------------- uploaded datasets (admin)
@datasets_router.get("/uploads", response_model=list[UserDatasetOut])
async def list_uploads(s: AsyncSession = Depends(get_session, scope="function")):
    return list((await s.execute(select(UserDataset).order_by(UserDataset.created_at.desc()))).scalars())


@datasets_router.get("/uploads/{ds_id}", response_model=UserDatasetOut)
async def get_upload(ds_id: str, s: AsyncSession = Depends(get_session, scope="function")):
    ud = await s.get(UserDataset, ds_id)
    if ud is None:
        raise NotFound("Upload", ds_id)
    return ud


@datasets_router.post("/upload", response_model=UserDatasetOut, status_code=202)
async def upload_dataset(request: Request, title: str = Form(..., min_length=2, max_length=120), description: str = Form("", max_length=1000),
                         notes: str = Form("", max_length=2000), examples: str = Form("", max_length=3000),
                         files: list[UploadFile] = File(...)):
    """Import CSV / TSV / Excel / SQLite files as a new read-only dataset. Runs in the background; poll /uploads/{id}."""
    p: auth.Principal = request.state.principal
    return await uploads.start(request.app, title=title, description=description, notes=notes, examples=examples.splitlines(),
                               files=files, user=p.username)


@datasets_router.delete("/{ds_id}", status_code=204)
async def delete_dataset(ds_id: str, request: Request):
    await uploads.delete(request.app, ds_id)
    return Response(status_code=204)
