from __future__ import annotations

from functools import lru_cache

from pydantic import SecretStr

from .shared.settings import CommonSettings


class Settings(CommonSettings):
    app_name: str = "data-analyst"
    # app data (history, events) as analyst_app
    database_url: SecretStr = SecretStr("postgresql+psycopg://analyst_app:analyst-dev@localhost:5433/analyst")
    # generated SQL runs ONLY through this SELECT-only role
    readonly_database_url: SecretStr = SecretStr("postgresql://analyst_ro:analyst-ro-dev@localhost:5433/analyst")
    data_schema: str = "retail"          # default dataset
    # every dataset (= schema) to serve; one whose schema has no tables yet is skipped (load them with datasets/load_samples.py)
    datasets: str = ("retail,chinook,northwind,pagila,bookings,bird_superhero,bird_student_club,bird_toxicology,"
                     "bird_thrombosis_prediction,bird_california_schools,bird_formula_1,bird_debit_card_specializing,bird_financial")
    max_upload_bytes: int = 200_000_000     # dataset uploads (CSV / Excel / SQLite); every other route keeps max_body_bytes
    # one model for every step by default: with 4 GB VRAM Ollama keeps one model loaded, so mixing models costs a swap per question
    llm_model: str = "ollama_chat/qwen2.5-coder:3b"
    sql_llm_model: str = "ollama_chat/qwen2.5-coder:3b"
    llm_num_ctx: int | None = 8192      # schema + column meanings + chat + steps: up to ~4000 tokens before the first step
    max_rows: int = 500
    query_timeout_ms: int = 5000
    max_repairs: int = 2            # legacy name: kept for the /dataset limits block
    max_question_chars: int = 1000
    # investigation budget: the agent keeps inspecting until the answer is found or the absence is proven, within these caps
    max_agent_steps: int = 14
    max_query_attempts: int = 6
    agent_time_budget_s: float = 180.0
    # chart agent: the model picks the chart from the valid options code lists (off: code alone decides)
    chart_agent: bool = False   # measured: the model agreed with the rules on 30/30 eval charts (evals/chart_results_after_agent.md)
    # meaning check: after the code checks pass, the model compares the question with a code-built description of the query
    # (services/sql_meaning.py); a mismatch gets one repair, a question with two meanings is put to the user.
    # Off: measured with qwen2.5-coder:3b it called 47% of correct answers wrong (turn accuracy 93.3% -> 65.0%,
    # evals/chat_results_meaning_on.md). Try it again with a stronger model.
    meaning_check: bool = False
    # admin login (browser). Seeded once into the users table on first start; change ADMIN_PASSWORD for anything non-local.
    admin_username: str = "admin"
    admin_password: SecretStr = SecretStr("password")
    session_ttl_hours: int = 8
    cookie_secure: bool = False       # set true behind HTTPS
    login_max_failures: int = 5
    login_lockout_minutes: int = 5


@lru_cache
def get_settings() -> Settings:
    return Settings()
