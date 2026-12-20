"""Runs one question (or one chat turn) through the graph in a background task and persists the outcome on the Analysis row."""
from __future__ import annotations

import asyncio
import re
import time
import uuid
from dataclasses import replace
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import func, select, update

from ..db.models import Analysis, Conversation
from ..db.session import session_scope
from ..schemas.agent import AnalysisPlan, AnalysisReport
from ..services import events
from ..services.memory import MEMORY_TURNS, memory_context, turn_messages
from ..services.question_type import WHY, WHY_NOTE
from ..services.sql_meaning import describe_sql
from ..shared.logging import get_logger
from ..shared.tracing import flush, graph_callbacks, run_span
from . import prompts
from .analysis import build_report, choose_angles, wants_analysis
from .graph import Deps, _usage, build_graph, safe_error, turn_input

log = get_logger("runner")

MESSAGES = {
    "rejected_unsafe": "The assistant wrote a query that isn't a plain read of this dataset, so it was not run. Nothing was changed. "
                       "Try asking again in other words.",
    "failed": "Couldn't find a working query within the investigation budget.",
}


class AnalysisRunner:
    def __init__(self, deps: Deps, dataset: str = "retail", checkpointer: BaseCheckpointSaver | None = None):
        self.deps, self.dataset = deps, dataset
        # chat memory = LangGraph short-term memory: one checkpointed thread per conversation (Postgres in the app,
        # in-process when none is given); each turn appends its question and answer to the thread's messages
        self.memory = checkpointer or InMemorySaver()
        self.graph = build_graph(deps).compile(checkpointer=self.memory)
        # one angle of a deep analysis: the same agent with smaller budgets (5 angles must fit in one analysis)
        self.angle_graph = build_graph(replace(deps, max_steps=6, max_queries=3, time_budget_s=min(75.0, deps.time_budget_s),
                                               chart_agent=False)).compile()
        self.analysis_budget_s = 300.0
        self._tasks: set[asyncio.Task] = set()

    async def start(self, question: str, conversation_id: str | None = None, mode: str | None = None) -> str:
        """mode: "analysis" (deep analysis), "question" (one query), or None: decided from the question's wording."""
        analysis = mode == "analysis" or (mode is None and wants_analysis(question))
        aid = str(uuid.uuid4())
        async with session_scope() as s:
            turn = 0
            if conversation_id:
                conv = await s.get(Conversation, conversation_id, with_for_update=True)
                turn = ((await s.execute(select(func.coalesce(func.max(Analysis.turn), 0))
                                            .where(Analysis.conversation_id == conversation_id))).scalar_one() or 0) + 1
                if conv is not None:
                    if turn == 1 and conv.title in ("", "New chat"):
                        conv.title = question[:80]
                    conv.updated_at = func.now()
            s.add(Analysis(id=aid, question=question, status="queued", conversation_id=conversation_id, turn=turn, dataset=self.dataset,
                           mode="analysis" if analysis else "question"))
        thread = conversation_id or aid
        t = asyncio.create_task(self._turn(aid, question, thread, conversation_id, analysis), name=f"analysis-{aid}")
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)
        return aid

    async def _turn(self, aid: str, question: str, thread: str, conversation_id: str | None, analysis: bool) -> None:
        if conversation_id:
            await self._ensure_memory(thread, conversation_id, aid)
        if analysis:
            await self._drive_analysis(aid, question, await self.recall(thread))
        else:
            await self._drive(aid, question, thread)
        await self.remember(aid, thread)

    def _thread(self, thread: str) -> RunnableConfig:
        return {"configurable": {"thread_id": thread}}

    async def recall(self, thread: str) -> list[dict[str, Any]]:
        """The remembered turns of a chat thread, oldest first."""
        snap = await self.graph.aget_state(self._thread(thread))
        return memory_context(snap.values.get("messages") or [])

    async def remember(self, aid: str, thread: str) -> None:
        """Append the finished turn (question + answer with its values) to the thread's messages."""
        try:
            async with session_scope() as s:
                a = await s.get(Analysis, aid)
                msgs = turn_messages(a) if a is not None and a.status not in ("queued", "running") else []
            if msgs:
                await self.graph.aupdate_state(self._thread(thread), {"messages": msgs}, as_node="explain_results")
        except Exception as e:   # noqa: BLE001 - the answer is saved; only the memory of it is missing
            log.warning("remember_failed", analysis_id=aid, error_type=type(e).__name__)

    async def _ensure_memory(self, thread: str, conversation_id: str, aid: str) -> None:
        """A chat from before the memory moved to the checkpointer (or after a restart without Postgres memory):
        seed its thread from the stored turns once."""
        snap = await self.graph.aget_state(self._thread(thread))
        if snap.values.get("messages"):
            return
        async with session_scope() as s:
            prev = (await s.execute(select(Analysis).where(Analysis.conversation_id == conversation_id, Analysis.id != aid,
                                                           Analysis.status.notin_(("queued", "running")))
                                    .order_by(Analysis.turn.desc()).limit(MEMORY_TURNS))).scalars().all()
            msgs = [m for a in reversed(prev) for m in turn_messages(a)]
        if msgs:
            await self.graph.aupdate_state(self._thread(thread), {"messages": msgs}, as_node="explain_results")

    async def forget(self, conversation_id: str) -> None:
        await self.memory.adelete_thread(conversation_id)

    async def wait_idle(self, timeout_s: float = 60) -> None:
        if self._tasks:
            await asyncio.wait_for(asyncio.gather(*list(self._tasks), return_exceptions=True), timeout_s)

    async def recover_interrupted(self) -> int:
        async with session_scope() as s:
            res = await s.execute(update(Analysis).where(Analysis.status.in_(("queued", "running")))
                                  .values(status="failed", error="Interrupted by a server restart. Ask again.", error_code="interrupted")
                                  .returning(Analysis.id))
            return len(list(res))

    async def _drive(self, aid: str, question: str, thread: str) -> None:
        t0 = time.perf_counter()
        with run_span("analyst_question", input={"question": question}, metadata={"analysis_id": aid}) as (trace_id, _):
            config: RunnableConfig = {"callbacks": graph_callbacks(), "run_name": "analyst_question", "metadata": {"analysis_id": aid},
                                      "recursion_limit": 4 * self.deps.max_steps + 20, "configurable": {"thread_id": thread}}
            try:
                final = await self.graph.ainvoke(turn_input(aid, question), config)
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
                a.answer_type = {"vague": "vague", "ask_user": "ask_user"}.get(final.get("error_code") or "", "not_in_data")
            elif outcome == "completed":
                a.answer_type = final.get("answer_type") if final.get("answer_type") in ("answer", "why") else "answer"
            else:
                a.answer_type = None
            a.notice = final.get("notice") if outcome == "completed" else None
            a.suggestions = list(final.get("suggestions") or [])
            a.insights = list(r.get("insights") or []) if outcome == "completed" else []
            if outcome == "completed":
                a.sql, a.columns, a.column_types, a.rows = final.get("sql_to_run"), r["columns"], r["types"], r["rows"]
                a.row_count, a.truncated, a.query_ms = r.get("row_count", len(r["rows"])), r.get("truncated", False), r.get("duration_ms")
                a.chart = r.get("chart") or {"type": "table", "alternatives": ["table"]}
                a.summary, a.key_findings, a.summary_source = r.get("summary"), r.get("key_findings") or [], r.get("summary_source")
                a.explanation = (draft.get("explanation") or a.explanation
                                 or describe_sql(a.sql or "", self.deps.catalog, self.deps.max_rows) or None)
                a.assumptions = draft.get("assumptions") or a.assumptions
                if a.checks and r["rows"]:
                    a.checks = [c for c in a.checks if c.get("severity") == "warning"]   # warnings the agent accepted stay visible
            elif outcome == "needs_clarification":
                a.error = draft.get("clarification") or "Please rephrase the question about the data."
                a.error_code = final.get("error_code") or "needs_clarification"
                if final.get("error_code") == "ask_user" and r.get("columns"):
                    # the agent asked which meaning the user wants: its best guess stays visible under the question
                    a.sql, a.columns, a.column_types, a.rows = final.get("sql_to_run"), r["columns"], r["types"], r["rows"]
                    a.row_count, a.truncated, a.query_ms = r.get("row_count", len(r["rows"])), r.get("truncated", False), r.get("duration_ms")
                    a.chart = {"type": "table", "alternatives": ["table"]}
                    a.explanation = draft.get("explanation") or describe_sql(a.sql or "", self.deps.catalog, self.deps.max_rows) or None
            else:
                last = (final.get("attempts") or [{}])[-1]
                a.error = error or final.get("error") or MESSAGES.get(outcome)
                a.error_code = (code or final.get("error_code") or (last.get("rule") if outcome == "rejected_unsafe" else None)
                                or ("budget_exhausted" if final.get("error") else outcome))
            await events.add(s, aid, "status", None, outcome, error=a.error)

    # ---------------------------------------------------------------- deep analysis
    async def _drive_analysis(self, aid: str, question: str, context: list[dict[str, Any]]) -> None:
        """Plan angles -> run each angle through the agent (own budgets) -> report checked against each angle's evidence."""
        t0 = time.perf_counter()
        d = self.deps
        why = bool(WHY.search(question))
        sections: list[dict[str, Any]] = []
        all_steps: list[dict[str, Any]] = []
        attempts: list[dict[str, Any]] = []
        error: str | None = None
        with run_span("analyst_analysis", input={"question": question}, metadata={"analysis_id": aid}) as (trace_id, _):
            config: RunnableConfig = {"callbacks": graph_callbacks(), "run_name": "analysis_angle", "metadata": {"analysis_id": aid},
                                      "recursion_limit": 4 * d.max_steps + 20}
            try:
                async with session_scope() as s:
                    a = await s.get(Analysis, aid)
                    if a:
                        a.status, a.stage = "running", "plan_analysis"
                    await events.add(s, aid, "node", "plan_analysis", "running")
                earlier = next((c.get("question") or "" for c in reversed(context)), "")
                planned: list[dict[str, str]] = []
                thought = ""
                try:
                    res = await d.llm.complete_structured(
                        prompts.analysis_plan_messages(question, d.catalog.describe(), d.data_facts, d.examples, earlier),
                        AnalysisPlan, name="plan_analysis")
                    await _usage(aid, res)
                    planned = [x.model_dump() for x in res.output.angles]
                    thought = res.output.thought
                except Exception as e:   # noqa: BLE001 - a failed plan falls back to the dataset's example questions
                    log.warning("analysis_plan_failed", analysis_id=aid, error_type=type(e).__name__)
                angles, by_model = choose_angles(planned, question, d.examples)
                async with session_scope() as s:
                    await events.add(s, aid, "node", "plan_analysis", "completed", text=thought,
                                     summary=f"{len(angles)} angles ({'planned by the model' if by_model else 'from example questions'})",
                                     angles=[x["question"] for x in angles])
                for i, angle in enumerate(angles, 1):
                    if time.perf_counter() - t0 > self.analysis_budget_s:
                        sections.append({**angle, "status": "skipped", "error": "The analysis time budget ran out before this angle."})
                        continue
                    async with session_scope() as s:
                        a = await s.get(Analysis, aid)
                        if a:
                            a.stage = f"angle {i}/{len(angles)}"
                        await events.add(s, aid, "node", "angle", "running", angle=i, of=len(angles), text=angle["question"])
                    try:
                        final = await self.angle_graph.ainvoke({"analysis_id": aid, "question": angle["question"], "context": []}, config)
                    except Exception as e:   # noqa: BLE001 - one failed angle doesn't sink the analysis
                        final = {"outcome": "failed", "error": safe_error(e)}
                    sec = self._section(angle, final)
                    sections.append(sec)
                    for st in final.get("steps") or []:
                        all_steps.append({**st, "n": len(all_steps) + 1, "angle": i})
                    attempts += [{**x, "stage": f"angle {i}: {x.get('stage', '')}"} for x in final.get("attempts") or []]
                    async with session_scope() as s:
                        await events.add(s, aid, "node", "angle", sec["status"], angle=i, of=len(angles), text=angle["question"],
                                         summary=(sec.get("summary") or sec.get("error") or "")[:300])
                draft: dict[str, Any] | None = None
                if any(x["status"] == "completed" for x in sections):
                    async with session_scope() as s:
                        a = await s.get(Analysis, aid)
                        if a:
                            a.stage = "write_report"
                        await events.add(s, aid, "node", "write_report", "running")
                    try:
                        rep = await d.llm.complete_structured(prompts.report_messages(question, sections, why), AnalysisReport,
                                                              name="write_report")
                        await _usage(aid, rep)
                        draft = rep.output.model_dump()
                    except Exception as e:   # noqa: BLE001 - the report is then built from the computed insights
                        log.warning("analysis_report_failed", analysis_id=aid, error_type=type(e).__name__)
                report = build_report(draft, sections)
            except Exception as e:   # noqa: BLE001
                log.warning("analysis_failed", analysis_id=aid, error_type=type(e).__name__)
                report, error = None, safe_error(e)
            finally:
                flush()
        done = [x for x in sections if x["status"] == "completed"]
        async with session_scope() as s:
            a = await s.get(Analysis, aid)
            if a is None:
                return
            a.stage, a.trace_id, a.mode = None, trace_id, "analysis"
            a.total_ms = int((time.perf_counter() - t0) * 1000)
            a.sections, a.steps, a.attempts = sections, all_steps, attempts
            a.tables_used = sorted({t for x in done for t in x.get("tables_used") or []})
            if report is not None and done:
                first = done[0]
                a.status, a.answer_type, a.report = "completed", "analysis", report
                a.summary, a.key_findings, a.summary_source = report["headline"], [f["text"] for f in report["findings"]], report["headline_source"]
                a.sql, a.columns, a.column_types, a.rows = first["sql"], first["columns"], first["types"], first["rows"]
                a.row_count, a.truncated, a.chart = first["row_count"], first.get("truncated", False), first["chart"]
                a.insights, a.suggestions = [], report["next_questions"]
                a.notice = WHY_NOTE if why else None
                a.explanation = f"Answered from {len(done)} of {len(sections)} angles, each a separate validated read-only query."
            else:
                a.status, a.error_code = "failed", "analysis_failed"
                a.error = error or "None of the angles of this analysis returned a confirmed result."
            await events.add(s, aid, "status", None, a.status, error=a.error)

    def _section(self, angle: dict[str, str], final: dict[str, Any]) -> dict[str, Any]:
        outcome = final.get("outcome") or "failed"
        r = final.get("result") or {}
        sec: dict[str, Any] = {**angle, "status": outcome, "sql": final.get("sql_to_run")}
        if outcome == "completed" and r and not r.get("rows"):     # proven empty: evidence of absence, not a finding
            sec.update(status="no_data", error=r.get("summary") or "No matching data.")
        elif outcome == "completed" and r:
            sec.update(columns=r["columns"], types=r["types"], rows=r["rows"][:50], row_count=r.get("row_count", len(r["rows"])),
                       truncated=r.get("truncated", False), chart=r.get("chart"), summary=r.get("summary"),
                       key_findings=r.get("key_findings") or [], insights=r.get("insights") or [],
                       checks=[c for c in final.get("checks") or [] if c.get("severity") == "warning"],
                       tables_used=sorted({t.lower() for t in re.findall(rf"\b{re.escape(self.deps.catalog.schema)}\.(\w+)",
                                                                         final.get("sql_to_run") or "")
                                           if t.lower() in self.deps.catalog.tables}))
        else:
            sec["error"] = ((final.get("draft") or {}).get("clarification") or final.get("error")
                            or MESSAGES.get(outcome, "No confirmed result."))
            if outcome == "completed":
                sec["status"] = "failed"
        return sec
