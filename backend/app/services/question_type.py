"""What kind of question is this? Decided by code before the agent runs, so every answer can say what it is.

Seen live (retail chat): "why the top 3 products generated most revenue?" and "can i know how it generates the most revenue?"
were both rewritten as "What are the reasons for ..." and answered by re-running the revenue ranking; "what is the
cancellation reason?" was answered with a count from the wrong products. A database records WHAT happened, not why, so:

  why          "why is X the top / why did it grow / how does it make the most revenue": the answer says the data can't
               establish a cause, then shows the measurable factors behind it (orders, units, price, customers, markets)
  event_reason "why do customers return products / the cancellation reason / why were orders late": a recorded reason
               would be a column; when no column holds one, the answer is "not in the data" plus what it can show instead
  vague        no measure, subject or thing to count ("show me the data", "how are we doing?", "what's the best one?"), or
               a follow-up that only repeats an earlier question: the user is asked to choose, with concrete options
  answer       everything else (the agent answers; assumptions it makes are listed with the answer)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .schema_inspector import Catalog

WHY = re.compile(
    r"^\s*(and\s+|but\s+|so\s+)?why\b|\bwhy (is|are|was|were|do|does|did|has|have)\b|\bhow come\b|"
    r"\b(what|which) (is|are|was|were)? ?(the )?(main |real |underlying |key )?(reasons?|causes?|drivers?|factors?)\b|"
    r"\b(reasons?|causes?|drivers?) (for|of|why|behind)\b|\bwhat (made|makes|caused|causes|drives|drove|explains)\b|"
    r"\bexplain (why|how)\b|\bhow ((does|did|do|is|was) )?(it|they|this|that|he|she|these|those)\b.{0,30}\b"
    r"(generate|get|make|earn|achieve|become|grow|sell|perform|win|lead)\w*", re.I)
# events whose cause would have to be RECORDED (a reason code), as opposed to "why is this product the top seller"
EVENT = re.compile(r"\b(cancel\w*|returns?|returned|returning|refund\w*|late|delay\w*|churn\w*|complain\w*|complaints?|"
                   r"leave|left|quit|unsubscrib\w*|reject\w*|fail\w*|abandon\w*|dispute\w*|chargebacks?)\b", re.I)
REASON_STEMS = ("reason", "cause", "why", "explanation")     # not "notes": northwind's employees.notes is a biography
GENERIC = {"data", "one", "ones", "thing", "things", "stuff", "everything", "anything", "something", "insight", "insights", "info",
           "information", "it", "this", "that", "them", "we", "us", "doing", "going", "status", "overview", "summary", "dataset",
           "database", "numbers", "number", "best", "worst", "good", "bad", "top", "interesting", "important", "show", "tell", "give"}
MEASURES = {"revenue", "sales", "sale", "sold", "sell", "selling", "spend", "spent", "spending", "profit", "income", "growth", "trend",
            "orders", "order", "count", "total", "average", "avg", "mean", "price", "prices", "cost", "costs", "amount", "quantity",
            "units", "share", "distribution", "monthly", "yearly", "daily", "weekly", "year", "month", "week", "day", "per", "by",
            "purchases", "purchased", "bought", "buy", "cancelled", "cancellations", "returns", "length", "duration", "many", "much"}
WORD = re.compile(r"[a-z][a-z0-9]+")
STOP = {"what", "whats", "the", "is", "are", "was", "were", "how", "me", "my", "our", "we", "you", "your", "can", "could", "would",
        "please", "to", "of", "in", "on", "for", "and", "or", "any", "some", "all", "about", "let", "see", "know", "which", "who",
        "do", "does", "did", "be", "an", "so", "now", "here", "there", "just", "really", "much", "very", "doing", "going", "get",
        "want", "need", "like", "look", "looking", "at", "with", "from", "am", "has", "have", "been", "ok", "okay", "hi", "hello"}


@dataclass
class QuestionType:
    kind: str = "answer"                          # answer | why | event_reason | vague
    reason: str = ""                              # one line: why it was classified so (shown in the trace)
    options: list[str] = field(default_factory=list)


def _stem(w: str) -> str:
    for suf in ("ies", "es", "s"):
        if w.endswith(suf) and len(w) > len(suf) + 2:
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


def vocabulary(catalog: Catalog) -> set[str]:
    """Words that name something in this dataset: table and column names and their parts, singular and plural."""
    out: set[str] = set()
    for t, tbl in catalog.tables.items():
        for name in [t, *(c.name for c in tbl.columns)]:
            for part in re.split(r"[_\W]+", name.lower()):
                if len(part) > 2 and part not in ("id", "no", "key", "code"):
                    out |= {part, _stem(part)}
    return out


def names_something(text: str, vocab: set[str]) -> bool:
    words = WORD.findall(text.lower())
    return any(w in vocab or _stem(w) in vocab or w in MEASURES for w in words if w not in GENERIC)


def has_reason_column(catalog: Catalog) -> bool:
    return any(s in c.name.lower() for tbl in catalog.tables.values() for c in tbl.columns for s in REASON_STEMS)


def _norm(s: str) -> str:
    return re.sub(r"\W+", " ", s.lower()).strip()


def classify(question: str, standalone: str, catalog: Catalog, context: list[dict] | None = None, *, follow_up: bool = False,
             examples: list[str] | None = None) -> QuestionType:
    q, sa = question.strip(), (standalone or question).strip()
    both = f"{q} {sa}"
    if WHY.search(q) or (follow_up and WHY.search(sa) and not names_something(q, vocabulary(catalog)) and len(q.split()) <= 12):
        ev = EVENT.search(both)
        if ev and not has_reason_column(catalog):
            return QuestionType("event_reason", f"asks for the reason behind '{ev.group(0)}', which would have to be recorded",
                                event_options(ev.group(0)))
        return QuestionType("why", "asks why: the data shows what happened, not the cause")
    if re.search(r"\b(reasons?|causes?)\b", both, re.I) and EVENT.search(both) and not has_reason_column(catalog):
        ev = EVENT.search(both)
        assert ev is not None
        return QuestionType("event_reason", f"asks for the reason behind '{ev.group(0)}'", event_options(ev.group(0)))
    vocab = vocabulary(catalog)
    content = [w for w in WORD.findall(f"{q} {sa}".lower()) if w not in STOP and w not in GENERIC]
    # vague = only generic words ("show me the data", "how are we doing?"); a request about something else entirely
    # ("write me a poem about the sea") has content words and goes to the agent, which says it's not about this data
    if not content and not names_something(sa, vocab) and not names_something(q, vocab):
        return QuestionType("vague", "doesn't say what to measure or which data it is about", (examples or [])[:4])
    if follow_up and context:
        earlier = {_norm(c.get("understood") or c.get("question") or ""): c for c in context}
        prev = earlier.get(_norm(sa))
        if prev and _norm(q) != _norm(prev.get("question") or ""):
            return QuestionType("vague", f"asks the same as turn {prev['turn']} again in other words",
                                repeat_options(prev, examples or []))
    return QuestionType()


def event_options(event: str) -> list[str]:
    e = event.lower().rstrip("s")
    noun = {"cancel": "cancellations", "cancelled": "cancellations", "cancellation": "cancellations", "return": "returns",
            "returned": "returns", "refund": "refunds", "late": "late orders", "delay": "delays", "delayed": "delays"}.get(e, f"{e}s")
    return [f"Which products have the most {noun}?", f"How many {noun} per month?", f"Which countries have the most {noun}?",
            f"Which customers have the most {noun}?"]


def repeat_options(prev: dict, examples: list[str]) -> list[str]:
    subject = prev.get("understood") or prev.get("question") or ""
    return [f"Break down {subject.rstrip('?')} by month", f"Break down {subject.rstrip('?')} by country",
            f"Units sold vs average price for: {subject.rstrip('?')}", *examples[:1]]


WHY_NOTE = ("The data doesn't record why this happened. These are the measurable factors behind it, not proven causes.")


def event_message(title: str, event: str) -> str:
    return (f"{title} doesn't record the reason for {event}: no table or column holds a reason. "
            "It can show when, where and for which products or customers they happen.")


def vague_message(reason: str) -> str:
    return f"This question is too vague to answer from the data: it {reason}. Pick one of the options, or say what to measure."
