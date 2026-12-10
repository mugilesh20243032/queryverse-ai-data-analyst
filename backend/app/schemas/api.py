from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class QuestionIn(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    dataset: str | None = Field(default=None, max_length=63)       # default dataset when omitted (the evaluation platform)
    mode: Literal["question", "analysis"] | None = None             # None: deep analysis when the wording asks for one

    @field_validator("question")
    @classmethod
    def strip(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 3:
            raise ValueError("question is too short")
        return v


class AnalysisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    dataset: str = "retail"
    conversation_id: str | None = None
    turn: int = 0
    kind: str = "question"
    question: str
    standalone_question: str | None = None
    context_turns: list[int] = []
    answer_type: str | None = None
    notice: str | None = None
    suggestions: list[str] = []
    insights: list[dict[str, Any]] = []
    mode: str = "question"
    sections: list[dict[str, Any]] = []
    report: dict[str, Any] | None = None
    status: str
    stage: str | None
    tables_used: list[str]
    sql: str | None
    original_sql: str | None
    assumptions: list[str]
    explanation: str | None
    attempts: list[dict[str, Any]]
    columns: list[str]
    column_types: list[str]
    rows: list[list[Any]]
    row_count: int
    truncated: bool
    chart: dict[str, Any] | None
    summary: str | None
    key_findings: list[str]
    summary_source: str | None = None
    steps: list[dict[str, Any]] = []
    checks: list[dict[str, Any]] = []
    investigation: dict[str, Any] | None = None
    error: str | None
    error_code: str | None
    query_ms: int | None
    total_ms: int | None
    model: str | None
    prompt_tokens: int
    completion_tokens: int
    trace_url: str | None = None
    feedback_rating: int | None
    feedback_comment: str | None
    created_at: datetime


class AnalysisSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    dataset: str = "retail"
    conversation_id: str | None = None
    question: str
    status: str
    row_count: int
    total_ms: int | None
    feedback_rating: int | None
    created_at: datetime


class FeedbackIn(BaseModel):
    rating: Literal[1, -1]
    comment: str | None = Field(default=None, max_length=500)


class SchemaColumn(BaseModel):
    name: str
    type: str
    nullable: bool
    description: str | None


class SchemaTable(BaseModel):
    name: str
    kind: str
    description: str | None
    approx_rows: int
    columns: list[SchemaColumn]
    references: list[str]
    primary_key: list[str] = []


class TableRows(BaseModel):
    table: str
    columns: list[str]
    types: list[str]
    rows: list[list[Any]]
    total: int
    limit: int
    offset: int
    order_by: str | None
    filter: dict[str, str] | None = None


class ValueHit(BaseModel):
    table: str
    column: str
    matches: list[list[Any]]           # [value, rows]


class ValueSearch(BaseModel):
    value: str
    found: bool
    match: str | None                  # exact | contains | all words | alias ... (how it was found)
    hits: list[ValueHit]
    searched: list[str]
    tried: list[str]


class ChartIn(BaseModel):
    type: str = Field(max_length=20)


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class MeOut(BaseModel):
    username: str
    role: str
    csrf_token: str | None


class ConversationIn(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    dataset: str | None = Field(default=None, max_length=63)


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    dataset: str = "retail"
    title: str
    created_at: datetime
    updated_at: datetime
    turns: int = 0
    last_status: str | None = None


class ConversationDetail(ConversationOut):
    messages: list[AnalysisOut] = []


class UserDatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    description: str
    notes: str
    examples: list[str]
    source_kind: str
    files: list[str]
    status: str
    progress: str | None
    error: str | None
    summary: dict[str, Any] | None
    created_by: str | None
    created_at: datetime
