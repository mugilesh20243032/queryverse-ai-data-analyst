"""Application data (schema `public`, role analyst_app): users and login sessions, chat conversations, question history
(one Analysis per chat turn), the agent's step trace, stage events, feedback.
The dataset lives in schema `retail` and is only ever queried through the read-only role."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, Index, Integer, SmallInteger, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

JsonType = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default="admin")        # only "admin" exists today
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuthSession(Base):
    """Server-side login session. The cookie holds a random token; only its SHA-256 is stored."""
    __tablename__ = "auth_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120), default="New chat")
    dataset: Mapped[str] = mapped_column(String(63), default="retail", server_default="retail")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True)


class Analysis(Base):
    __tablename__ = "analyses"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    conversation_id: Mapped[str | None] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    turn: Mapped[int] = mapped_column(Integer, default=0)
    dataset: Mapped[str] = mapped_column(String(63), default="retail", server_default="retail", index=True)
    kind: Mapped[str] = mapped_column(String(16), default="question")       # question | follow_up | revisualize
    question: Mapped[str] = mapped_column(Text)
    standalone_question: Mapped[str | None] = mapped_column(Text)           # a follow-up rewritten with the chat's context
    context_turns: Mapped[list[int]] = mapped_column(JsonType, default=list, server_default="[]")   # earlier turns a follow-up used
    answer_type: Mapped[str | None] = mapped_column(String(16))           # answer | why | vague | not_in_data
    notice: Mapped[str | None] = mapped_column(Text)                      # shown above the answer ("the data doesn't record why")
    suggestions: Mapped[list[str]] = mapped_column(JsonType, default=list, server_default="[]")   # questions offered to pick
    insights: Mapped[list[dict[str, Any]]] = mapped_column(JsonType, default=list, server_default="[]")   # computed in code
    mode: Mapped[str] = mapped_column(String(16), default="question", server_default="question")     # question | analysis
    sections: Mapped[list[dict[str, Any]]] = mapped_column(JsonType, default=list, server_default="[]")   # deep analysis angles
    report: Mapped[dict[str, Any] | None] = mapped_column(JsonType)        # deep analysis: headline, findings, caveats
    status: Mapped[str] = mapped_column(String(24), default="queued", index=True)
    # queued|running|completed|needs_clarification|rejected_unsafe|failed
    stage: Mapped[str | None] = mapped_column(String(40))
    tables_used: Mapped[list[str]] = mapped_column(JsonType, default=list)
    sql: Mapped[str | None] = mapped_column(Text)                 # the SQL that actually ran (validated, LIMIT-enforced)
    original_sql: Mapped[str | None] = mapped_column(Text)        # the model's first draft, kept for transparency
    assumptions: Mapped[list[str]] = mapped_column(JsonType, default=list)
    explanation: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[list[dict[str, Any]]] = mapped_column(JsonType, default=list)   # each draft + sanitised error
    columns: Mapped[list[str]] = mapped_column(JsonType, default=list)
    column_types: Mapped[list[str]] = mapped_column(JsonType, default=list)
    rows: Mapped[list[list[Any]]] = mapped_column(JsonType, default=list)
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    truncated: Mapped[bool] = mapped_column(default=False)
    chart: Mapped[dict[str, Any] | None] = mapped_column(JsonType)
    summary: Mapped[str | None] = mapped_column(Text)
    key_findings: Mapped[list[str]] = mapped_column(JsonType, default=list)
    summary_source: Mapped[str | None] = mapped_column(String(10))       # model | computed (model summary failed the number check)
    error: Mapped[str | None] = mapped_column(Text)
    error_code: Mapped[str | None] = mapped_column(String(40))
    query_ms: Mapped[int | None] = mapped_column(Integer)
    total_ms: Mapped[int | None] = mapped_column(Integer)
    model: Mapped[str | None] = mapped_column(String(80))
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    trace_id: Mapped[str | None] = mapped_column(String(64))
    # the agent's investigation: every step (thought, tool, args, observation), result checks and the absence proof
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JsonType, default=list)
    checks: Mapped[list[dict[str, Any]]] = mapped_column(JsonType, default=list)
    investigation: Mapped[dict[str, Any] | None] = mapped_column(JsonType)
    feedback_rating: Mapped[int | None] = mapped_column(SmallInteger)      # +1 / -1
    feedback_comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class UserDataset(Base):
    """A dataset an admin uploaded (CSV / Excel / SQLite), imported into its own schema `u_<name>`."""
    __tablename__ = "user_datasets"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)            # = schema name
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")                      # extra hints for the agent
    examples: Mapped[list[str]] = mapped_column(JsonType, default=list)
    source_kind: Mapped[str] = mapped_column(String(32), default="")         # csv | excel | sqlite (combined with +)
    files: Mapped[list[str]] = mapped_column(JsonType, default=list)
    status: Mapped[str] = mapped_column(String(16), default="importing")     # importing | ready | failed
    progress: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[dict[str, Any] | None] = mapped_column(JsonType)         # tables/rows, keys found
    created_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AnalysisEvent(Base):
    __tablename__ = "analysis_events"
    seq: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    analysis_id: Mapped[str] = mapped_column(ForeignKey("analyses.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(20))
    node: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[str | None] = mapped_column(String(24))
    data: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (Index("ix_analysis_events_aid_seq", "analysis_id", "seq"),)
