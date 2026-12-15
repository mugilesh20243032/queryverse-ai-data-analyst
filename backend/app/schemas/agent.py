from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# The order of fields matters: the model generates `thought` FIRST, so the UI can stream the reasoning before the action.
ACTIONS = ("run_query", "find_value", "distinct_values", "column_profile", "describe_table", "sample_rows", "accept_result", "clarify", "not_in_data")


class AgentStep(BaseModel):
    thought: str = Field(max_length=800, description="What you know so far and why the next action is the right one")
    action: Literal["run_query", "find_value", "distinct_values", "column_profile", "describe_table", "sample_rows",
                    "accept_result", "clarify", "not_in_data"]
    table: str = Field(default="", max_length=80, description="Table/view for inspection tools, e.g. sales")
    column: str = Field(default="", max_length=80, description="Column for distinct_values / column_profile / find_value")
    value: str = Field(default="", max_length=200, description="Value to search for with find_value")
    sql: str = Field(default="", max_length=4000, description="run_query: one PostgreSQL SELECT")
    assumptions: list[str] = Field(default_factory=list, max_length=6)
    explanation: str = Field(default="", max_length=600, description="run_query: what the query computes, 1-2 sentences")
    message: str = Field(default="", max_length=300, description="clarify: the question for the user; accept_result: why the warning is fine; "
                                                         "not_in_data: what the data lacks and the closest measure it has")


class FollowUp(BaseModel):
    thought: str = Field(max_length=500)
    is_follow_up: bool = Field(description="True if the new message depends on the previous answer (refines, filters, compares, 'what about X')")
    refers_to_turn: int = Field(default=0, ge=0, le=100_000, description="The earlier turn it depends on; 0 if it is not a follow-up")
    standalone_question: str = Field(max_length=600, description="The new message rewritten as a complete question on its own")


class MeaningCheck(BaseModel):
    thought: str = Field(default="", max_length=500, description="Compare what the question asks with what the query returns")
    verdict: Literal["matches", "mismatch", "ambiguous"] = Field(
        description="matches: the query answers the question; mismatch: it answers something else; "
                    "ambiguous: the question itself has two or more reasonable meanings in this data")
    problem: str = Field(default="", max_length=300, description="mismatch/ambiguous: what differs, in one sentence")
    fix_hint: str = Field(default="", max_length=300, description="mismatch: what the query must change")
    question_for_user: str = Field(default="", max_length=200, description="ambiguous: one short question that lets the user choose")
    readings: list[str] = Field(default_factory=list, max_length=3,
                                description="ambiguous: 2-3 complete questions, one per meaning, the most likely first")


class ChartPick(BaseModel):
    thought: str = Field(default="", max_length=400)
    chart: str = Field(max_length=20)
    reason: str = Field(default="", max_length=200)


class ResultSummary(BaseModel):
    summary: str = Field(max_length=600)
    key_findings: list[str] = Field(default_factory=list, max_length=4)


class Angle(BaseModel):
    question: str = Field(max_length=240)
    purpose: str = Field(default="", max_length=160)


class AnalysisPlan(BaseModel):
    """Deep analysis: the angles (sub-questions) that together answer an open question."""
    thought: str = Field(default="", max_length=500)
    angles: list[Angle] = Field(default_factory=list, max_length=8)


class Finding(BaseModel):
    text: str = Field(max_length=400)
    angle: int = Field(default=0, ge=0, le=10)        # which angle (1-based) the finding rests on


class AnalysisReport(BaseModel):
    headline: str = Field(max_length=500)
    findings: list[Finding] = Field(default_factory=list, max_length=8)
    caveats: list[str] = Field(default_factory=list, max_length=4)
    next_questions: list[str] = Field(default_factory=list, max_length=4)
