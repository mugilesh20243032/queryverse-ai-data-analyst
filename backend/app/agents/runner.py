"""Runs one question (or one chat turn) through the graph in a background task and persists the outcome on the Analysis row."""
from __future__ import annotations

import asyncio
import re
import time
import uuid
from typing import Any

from langchain_core.runnables import RunnableConfig
from sqlalchemy import func, select, update

from ..db.models import Analysis, Conversation
from ..db.session import session_scope
from ..services import events
from ..services.memory import MEMORY_TURNS, REMEMBERED, turn_memory
from ..shared.logging import get_logger
from ..shared.tracing import flush, graph_callbacks, run_span
from .graph import Deps, build_graph, safe_error

log = get_logger("runner")

MESSAGES = {
    "rejected_unsafe": "This request was blocked: only read-only questions about the dataset are allowed.",
    "failed": "Couldn't find a working query within the investigation budget.",
}


class AnalysisRunner:
    def __init__(self, deps: Deps, dataset: str = "retail"):
        self.deps, self.dataset = deps, dataset
        self.graph = build_graph(deps).compile()
        self._tasks: set[asyncio.Task] = set()

    async def start(self, question: str, conversation_id: str | None = None) -> str:
        aid = str(uuid.uuid4())
        context: list[dict[str, Any]] = []
        async with session_scope() as s:
            turn = 0
            if conversation_id:
                conv = await s.get(Conversation, conversation_id, with_for_update=True)
                turn = ((await s.execute(select(func.coalesce(func.max(Analysis.turn), 0))
                                            .where(Analysis.conversation_id == conversation_id))).scalar_one() or 0) + 1
                prev = (await s.execute(select(Analysis).where(Analysis.conversation_id == conversation_id, Analysis.status.in_(REMEMBERED))
                                        .order_by(Analysis.turn.desc()).limit(MEMORY_TURNS))).scalars().all()
                context = [turn_memory(a) for a in reversed(prev)]
                if conv is not None:
                    if turn == 1 and conv.title in ("", "New chat"):
                        conv.title = question[:80]
                    conv.updated_at = func.now()
            s.add(Analysis(id=aid, question=question, status="queued", conversation_id=conversation_id, turn=turn, dataset=self.dataset))
        t = asyncio.create_task(self._drive(aid, question, context), name=f"analysis-{aid}")
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)
        return aid

    async def wait_idle(self, timeout_s: float = 60) -> None:
        if self._tasks:
            await asyncio.wait_for(asyncio.gather(*list(self._tasks), return_exceptions=True), timeout_s)

    async def recover_interrupted(self) -> int:
        async with session_scope() as s:
            res = await s.execute(update(Analysis).where(Analysis.status.in_(("queued", "running")))
                                  .values(status="failed", error="Interrupted by a server restart. Ask again.", error_code="interrupted")
                                  .returning(Analysis.id))
            return len(list(res))

    async def _drive(self, aid: str, question: str, context: list[dict[str, Any]]) -> None:
        t0 = time.perf_counter()
        with run_span("analyst_question", input={"question": question}, metadata={"analysis_id": aid}) as (trace_id, _):
            config: RunnableConfig = {"callbacks": graph_callbacks(), "run_name": "analyst_question", "metadata": {"analysis_id": aid},
                                      "recursion_limit": 4 * self.deps.max_steps + 20}
            try:
                final = await self.graph.ainvoke({"analysis_id": aid, "question": question, "context": context}, config)
                error, code = None, None
            except Exception as e:
                log.warning("analysis_failed", analysis_id=aid, error_type=type(e).__name__)
                final, error, code = {}, safe_error(e), getattr(e, "code", "internal_error")
            finally:
                flush()
        outcome = final.get("outcome") or "failed"
        r = final.get("result") or {}
        draft = final.get("draft") or {}
        async with session_scope() as s:
            a = await s.get(Analysis, aid)
            if a is None:
                return
            a.status, a.stage, a.trace_id = outcome, None, trace_id
            a.attempts = final.get("attempts", a.attempts)
            a.steps = final.get("steps", a.steps)
            a.checks = final.get("checks", a.checks)
            a.investigation = final.get("diagnosis", a.investigation)
            a.kind = final.get("kind") or a.kind
            if final.get("focus") and a.kind in ("follow_up", "revisualize"):
                a.context_turns = [final["focus"]]
            if final.get("standalone") and final.get("standalone") != question:
                a.standalone_question = final["standalone"]
            used = re.findall(rf"\b{re.escape(self.deps.catalog.schema)}\.(\w+)", final.get("sql_to_run") or "")
            a.tables_used = sorted({t.lower() for t in used if t.lower() in self.deps.catalog.tables})
            a.total_ms = int((time.perf_counter() - t0) * 1000)
            # the outcome decides first (the agent may end in "not in the data" after a turn classified as a question)
            if outcome == "needs_clarification":
                a.answer_type = "vague" if final.get("error_code") == "vague" else "not_in_data"
            elif outcome == "completed":
                a.answer_type = final.get("answer_type") if final.get("answer_type") in ("answer", "why") else "answer"
            else:
                a.answer_type = None
            a.notice = final.get("notice") if outcome == "completed" else None
            a.suggestions = list(final.get("suggestions") or [])
            if outcome == "completed":
                a.sql, a.columns, a.column_types, a.rows = final.get("sql_to_run"), r["columns"], r["types"], r["rows"]
                a.row_count, a.truncated, a.query_ms = r.get("row_count", len(r["rows"])), r.get("truncated", False), r.get("duration_ms")
                a.chart = r.get("chart") or {"type": "table", "alternatives": ["table"]}
                a.summary, a.key_findings, a.summary_source = r.get("summary"), r.get("key_findings") or [], r.get("summary_source")
                a.explanation = draft.get("explanation") or a.explanation
                a.assumptions = draft.get("assumptions") or a.assumptions
                if a.checks and r["rows"]:
                    a.checks = [c for c in a.checks if c.get("severity") == "warning"]   # warnings the agent accepted stay visible
            elif outcome == "needs_clarification":
                a.error = draft.get("clarification") or "Please rephrase the question about the data."
                a.error_code = final.get("error_code") or "needs_clarification"
            else:
                last = (final.get("attempts") or [{}])[-1]
                a.error = error or final.get("error") or MESSAGES.get(outcome)
                a.error_code = (code or final.get("error_code") or (last.get("rule") if outcome == "rejected_unsafe" else None)
                                or ("budget_exhausted" if final.get("error") else outcome))
            await events.add(s, aid, "status", None, outcome, error=a.error)
