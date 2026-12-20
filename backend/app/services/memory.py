"""Chat memory: what the agent remembers about earlier turns of a conversation.

A follow-up like "by whom?" or "which year do these artists belong to?" can only be resolved from the earlier ANSWERS, not
just the earlier questions. Each turn is remembered with the question as it was understood, how it ended, the SQL, and the
values it returned (a few rows); older turns are kept to a one-line gist so a small model isn't flooded.

The rows come from the stored result, so the memory never contains anything the database didn't return.

Storage is LangGraph's short-term memory: each chat is a checkpointed thread (thread_id = conversation id) whose
`messages` channel holds one HumanMessage + AIMessage pair per turn. The AIMessage carries the turn's record in
`additional_kwargs["turn_memory"]`; `memory_context` picks the window with langchain_core's `trim_messages`.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, trim_messages

from ..db.models import Analysis

MEMORY_TURNS = 6          # turns loaded from the conversation (completed, failed or "not in the data")
DETAILED_TURNS = 3        # the most recent turns (and the one a follow-up points at) are shown with their values
ROWS_SHOWN = 5
REMEMBERED = ("completed", "failed", "needs_clarification")
ROWS_KEPT = 100           # rows a turn keeps in memory (a chart redraw reloads the full result from the database)


def turn_memory(a: Analysis) -> dict[str, Any]:
    """One remembered turn. `rows` keeps the full stored result (re-drawing a chart needs it); prompts show a few rows."""
    return {"analysis_id": a.id, "turn": a.turn, "question": a.question, "understood": a.standalone_question or a.question, "status": a.status,
            "kind": a.kind, "sql": a.sql, "columns": a.columns, "types": a.column_types, "rows": a.rows, "row_count": a.row_count,
            "truncated": a.truncated, "explanation": a.explanation, "summary": a.summary, "error": a.error,
            "error_code": a.error_code, "suggestions": list(a.suggestions or []), "chart": (a.chart or {}).get("type")}


def _cell(v: Any, n: int = 48) -> str:
    s = "NULL" if v is None else str(v)
    return s if len(s) <= n else s[: n - 1] + "…"


def _clip(s: str | None, n: int) -> str:
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def asked_user(context: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The previous turn, when it ended by asking the user to choose (the new message is the reply)."""
    last = context[-1] if context else None
    return last if last and last.get("status") == "needs_clarification" and last.get("error_code") == "ask_user" else None


def last_answered(context: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The most recent turn that returned data (what "show it as a pie" or "them" usually means)."""
    return next((c for c in reversed(context) if c.get("status") == "completed" and c.get("columns")), None)


def answer_labels(c: dict[str, Any] | None, limit: int = 10) -> list[str]:
    """The names an earlier answer returned (its first text column that isn't an id), when it returned few enough rows to
    stand for "them" / "it". Empty for long or purely numeric results."""
    if not c or c.get("status") != "completed" or not c.get("rows") or (c.get("row_count") or len(c["rows"])) > limit:
        return []
    cols, types = c.get("columns") or [], c.get("types") or []
    idx = next((i for i, (n, t) in enumerate(zip(cols, types, strict=False))
                if t not in ("int", "float", "numeric") and not re.search(r"(^|_)(id|code|no|key)$", n.lower())), None)
    if idx is None:
        return []
    # a first name next to a last name is one name (seen live: "they" = Alain, Ayrton...: the agent filtered on first names)
    last = next((i for i, n in enumerate(cols) if re.fullmatch(r"surname|last_?name", n.lower())), None)
    first = next((i for i, n in enumerate(cols) if re.fullmatch(r"forename|first_?name", n.lower())), None)
    pair = (first, last) if first is not None and last is not None and idx in (first, last) else None
    out: list[str] = []
    for r in c["rows"]:
        v = " ".join(str(r[i]) for i in pair if r[i]) or None if pair else r[idx]
        if v is not None and str(v) not in out:
            out.append(str(v))
    return out


def _fold(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().strip()


def repair_names(text: str, c: dict[str, Any] | None, limit: int = 10) -> str:
    """Put back names a rewrite copied wrongly from an earlier answer (seen live: 'Helena Holod' for Helena | Holý, and
    'Lost' for the album 'Lost, Season 3'; the agent then filtered on a name that doesn't exist).
    - a quoted value equal to one answer value apart from accents, or the start of exactly one answer value;
    - a two-column name (first | last) whose second part was garbled but starts with the same letters."""
    if not c or c.get("status") != "completed" or not c.get("rows"):
        return text
    rows = c["rows"][:limit]
    values = list(dict.fromkeys(v for r in rows for v in r if isinstance(v, str) and v.strip()))

    def quoted(m: re.Match[str]) -> str:
        inner = m.group(2)
        if inner in values:
            return m.group(0)
        f = _fold(inner)
        hits = [v for v in values if _fold(v) == f] or [v for v in values if len(f) >= 3 and _fold(v).startswith(f)]
        return f"{m.group(1)}{hits[0]}{m.group(3)}" if len(hits) == 1 else m.group(0)

    text = re.sub(r"(')([^']{2,80})(')", quoted, text)
    text = re.sub(r"(\")([^\"]{2,80})(\")", quoted, text)
    text = re.sub(r"(“)([^”]{2,80})(”)", quoted, text)
    for r in rows:
        cells = [v if isinstance(v, str) else None for v in r]
        for a, b in zip(cells, cells[1:], strict=False):
            if not a or not b or " " in b or b in text:
                continue
            m = re.search(rf"\b{re.escape(a)}\s+([^\s,.?!;:'\"]+)", text)
            if m and m.group(1) != b and _fold(m.group(1))[:2] == _fold(b)[:2]:
                text = text[:m.start(1)] + b + text[m.end(1):]
    return text


def _outcome(c: dict[str, Any]) -> str:
    if c["status"] == "completed":
        return f"answered, {c.get('row_count', 0)} row(s)" if c.get("row_count") else "answered: no matching data"
    if c["status"] == "needs_clarification" and c.get("error_code") == "ask_user":
        opts = " | ".join(_clip(o, 120) for o in c.get("suggestions") or [])
        return f"the assistant asked the user: {_clip(c.get('error'), 200)}" + (f" Options: {opts}" if opts else "")
    if c["status"] == "needs_clarification":
        return f"not answerable from the data: {_clip(c.get('error'), 160)}"
    return "failed, no answer"


def _detail(c: dict[str, Any], with_sql: bool) -> str:
    lines = [f"Turn {c['turn']}: \"{_clip(c['question'], 200)}\""]
    if c.get("understood") and c["understood"] != c["question"]:
        lines.append(f"  understood as: \"{_clip(c['understood'], 200)}\"")
    lines.append(f"  outcome: {_outcome(c)}")
    if c["status"] == "completed" and c.get("summary"):
        lines.append(f"  answer: {_clip(c['summary'], 260)}")
    if c["status"] == "completed" and c.get("columns") and c.get("rows"):
        shown = c["rows"][:ROWS_SHOWN]
        lines.append(f"  values (columns {', '.join(c['columns'])}):")
        lines += [f"    - {' | '.join(_cell(v) for v in r)}" for r in shown]
        more = (c.get("row_count") or len(c["rows"])) - len(shown)
        if more > 0:
            lines.append(f"    (+{more} more rows)")
    if with_sql and c.get("sql"):
        lines.append(f"  SQL: {_clip(c['sql'], 600)}")
    return "\n".join(lines)


def memory_text(context: list[dict[str, Any]], focus: int | None = None, with_sql: bool = True) -> str:
    """Earlier turns, oldest first. The last DETAILED_TURNS (and the `focus` turn) carry their values; older ones a gist."""
    if not context:
        return ""
    detailed = {c["turn"] for c in context[-DETAILED_TURNS:]} | ({focus} if focus else set())
    out = []
    for c in context:
        if c["turn"] in detailed:
            out.append(_detail(c, with_sql))
        else:
            gist = f" -> {_clip(c.get('summary'), 120)}" if c["status"] == "completed" and c.get("summary") else ""
            out.append(f"Turn {c['turn']}: \"{_clip(c['understood'], 160)}\" ({_outcome(c)}){gist}")
    return "\n".join(out)


def turn_messages(a: Analysis) -> list[AnyMessage]:
    """One turn as chat messages: what the user typed, and what the agent answered with its record attached."""
    mem = turn_memory(a)
    mem["rows"] = (mem.get("rows") or [])[:ROWS_KEPT]
    return [HumanMessage(content=a.question, id=f"{a.id}:q"),
            AIMessage(content=_detail(mem, with_sql=False), id=f"{a.id}:a", additional_kwargs={"turn_memory": mem})]


def memory_context(messages: list[AnyMessage], turns: int = MEMORY_TURNS) -> list[dict[str, Any]]:
    """The remembered turns, oldest first: the last `turns` exchanges of the thread."""
    window = trim_messages(messages, strategy="last", token_counter=len, max_tokens=2 * turns, start_on="human")
    out = []
    for m in window:
        mem = m.additional_kwargs.get("turn_memory") if isinstance(m, AIMessage) else None
        if mem and mem.get("status") in REMEMBERED:
            out.append(mem)
    return out


FILLER = {"list", "show", "name", "names", "them", "these", "those", "their", "there", "they", "what", "which", "mean", "many",
          "much", "more", "give", "tell", "about", "each", "every", "with", "from", "does", "have", "also", "only", "please",
          "want", "know", "same", "again", "like", "into", "then", "than", "that", "this", "were", "will", "would", "could"}


def content_words(message: str) -> set[str]:
    """The words that name something ("customers", "france"); empty for a bare "list them out" / "i mean their names"."""
    return {w for w in re.findall(r"[a-z0-9]{4,}", _fold(message)) if w not in FILLER}


def mentions_turn(message: str, c: dict[str, Any] | None) -> bool:
    """Does the message name something from that turn (its question or the values it returned)? "list them out" names
    nothing, so it means the latest turn, not an older one the model picked."""
    if not c:
        return False
    words = content_words(message)
    hay = _fold(" ".join([c.get("question") or "", c.get("understood") or "", *answer_labels(c, 50)]))
    return any(re.sub(r"(ies|y|s)$", "", w) in hay for w in words)          # "countries" names a turn about "country"
