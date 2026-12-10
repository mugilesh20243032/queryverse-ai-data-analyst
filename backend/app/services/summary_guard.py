"""Grounding for the natural-language summary.

1. Facts (max, min, total, first/last) are computed deterministically from the result and given to the model, so it never
   has to do arithmetic.
2. Every number the model writes must appear in the result rows or in those facts (rounding-tolerant). Otherwise the summary
   is replaced by a deterministic one built from the facts: a fluent wrong number is worse than a plain correct sentence.
"""
from __future__ import annotations

import re
from typing import Any

NUMERIC = {"int", "float", "numeric"}
_NUM = re.compile(r"(?<![\w.])-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.])-?\d+(?:\.\d+)?")


def _fmt(v: Any) -> str:
    if isinstance(v, float):
        return f"{v:,.2f}"
    if isinstance(v, int):
        return f"{v:,}"
    s = str(v)
    return s[:10] if re.match(r"\d{4}-\d{2}-\d{2}T", s) else s


def is_identifier(name: str) -> bool:
    n = name.lower()
    return n in ("id", "no", "key", "code") or n.endswith(("_id", "_no", "_key", "_code", "_ref")) or n.startswith("id_")


def _calendar(columns: list[str], types: list[str], rows: list[list[Any]]) -> set[int]:
    from .charts import profile  # local: charts is the profiler, imported lazily to keep this module light
    return {c.i for c in profile(columns, types, rows) if c.role == "calendar"} if rows else set()


def compute_facts(columns: list[str], types: list[str], rows: list[list[Any]]) -> dict[str, Any]:
    """Deterministic facts about the first numeric column, labelled by the first non-numeric column (if any)."""
    facts: dict[str, Any] = {"row_count": len(rows)}
    # identifiers (flight_id, invoice_no, ...) are numbers but not measures: their max or sum means nothing; nor is a
    # year or month-number column ("Highest year: 2,011", "Sum of year: 4,021" was seen live)
    num = [i for i, t in enumerate(types) if t in NUMERIC and not is_identifier(columns[i]) and i not in _calendar(columns, types, rows)]
    if not rows or not num:
        return facts
    vi = num[0]
    li = next((i for i, t in enumerate(types) if t not in NUMERIC or i in _calendar(columns, types, rows)), None)
    vals = [(r[li] if li is not None else None, r[vi]) for r in rows if isinstance(r[vi], (int, float))]
    if not vals:
        return facts
    hi = max(vals, key=lambda x: x[1])
    lo = min(vals, key=lambda x: x[1])
    facts.update({"measure": columns[vi], "max": {"label": hi[0], "value": hi[1]}, "min": {"label": lo[0], "value": lo[1]}})
    if len(vals) > 1:
        facts["total"] = round(sum(v for _, v in vals), 2)
        facts["first"] = {"label": vals[0][0], "value": vals[0][1]}
        facts["last"] = {"label": vals[-1][0], "value": vals[-1][1]}
    return facts


def _fmt_label(v: Any) -> str:
    return str(v) if isinstance(v, int) and not isinstance(v, bool) else _fmt(v)     # a year or id label: 2011, not 2,011


def facts_text(f: dict[str, Any]) -> str:
    if "measure" not in f:
        return f"{f['row_count']} row(s) returned."
    m = f["measure"]
    parts = [f"{f['row_count']} row(s)."]
    if f["row_count"] == 1:
        parts.append(f"{m} = {_fmt(f['max']['value'])}" + (f" ({_fmt_label(f['max']['label'])})" if f["max"]["label"] is not None else "") + ".")
    else:
        lab = lambda x: f" ({_fmt_label(x['label'])})" if x["label"] is not None else ""  # noqa: E731
        parts.append(f"Highest {m}: {_fmt(f['max']['value'])}{lab(f['max'])}. Lowest {m}: {_fmt(f['min']['value'])}{lab(f['min'])}.")
        parts.append(f"Sum of {m} across rows: {_fmt(f['total'])}.")
    return " ".join(parts)


def _numbers(text: str) -> list[float]:
    out = []
    for tok in _NUM.findall(text):
        try:
            out.append(float(tok.replace(",", "")))
        except ValueError:
            pass
    return out


def _allowed(rows: list[list[Any]], facts: dict[str, Any], extra: Any = ()) -> set[float]:
    vals: set[float] = set()

    def add(v: Any) -> None:
        if isinstance(v, bool):
            return
        if isinstance(v, (int, float)):
            vals.add(float(v))
        elif isinstance(v, str):
            for n in _numbers(v):     # numbers inside labels and dates (years, months, ids)
                vals.add(n)

    for r in rows:
        for v in r:
            add(v)
    for k in ("total", "row_count"):
        if k in facts:
            add(facts[k])
    for v in extra:          # numbers computed by the insight engine (shares, changes, ratios)
        add(v)
    return vals


_COUNTED = re.compile(r"(?<![\w.])(\d+(?:,\d{3})*)\s+(times|cancellations?|orders?|purchases?|sales|units|returns?|invoices?)\b", re.I)


def summary_is_grounded(summary: str, rows: list[list[Any]], facts: dict[str, Any], extra: Any = ()) -> bool:
    # "cancelled 10 times each" when the result had 10 rows and no counts: a count must come from the rows themselves,
    # never from the row count or the small-number allowance
    in_rows = _allowed(rows, {}, extra)
    for m in _COUNTED.finditer(summary):
        if float(m.group(1).replace(",", "")) not in in_rows:
            return False
    allowed = _allowed(rows, facts, extra)
    for n in _numbers(summary):
        if n in (0, 1, 2, 3, 4, 5, 10) and float(n).is_integer():   # small counting words ("top 5", "1 row") are fine
            continue
        if not any(abs(n - a) <= max(0.01, abs(a) * 0.005) or round(a) == n or round(a, 1) == n for a in allowed):
            return False
    return True


def fallback_summary(question: str, facts: dict[str, Any], columns: list[str] | None = None, types: list[str] | None = None,
                     rows: list[list[Any]] | None = None, insights: list[dict[str, Any]] | None = None) -> str:
    """A plain sentence built only from the result: the values themselves for a short answer, otherwise the computed facts,
    then the top computed insights (they are correct by construction)."""
    base = _fallback(question, facts, columns, types, rows)
    extra = [i["text"] for i in (insights or [])[:2]]
    return " ".join([base, *extra])


def _fallback(question: str, facts: dict[str, Any], columns: list[str] | None, types: list[str] | None,
              rows: list[list[Any]] | None) -> str:
    if not rows or not columns:
        return f"Result for: {question.rstrip('?')}. {facts_text(facts)}"
    types = types or [""] * len(columns)
    if len(rows) == 1:
        if len(columns) == 1:
            return f"{_fmt(rows[0][0])}."
        return "; ".join(f"{c.replace('_', ' ')}: {_fmt(v)}" for c, v in zip(columns, rows[0], strict=False)) + "."
    cal = _calendar(columns, types, rows)
    label = next((i for i, (c, t) in enumerate(zip(columns, types, strict=False)) if (t not in NUMERIC or i in cal) and not is_identifier(c)), 0)
    if label in cal:
        shown = [str(r[label]) for r in rows[:8]]
        head = f"{', '.join(shown)}{' …' if len(rows) > 8 else ''} ({len(rows)} rows)."
        return f"{head} {facts_text(facts)}" if "measure" in facts else head
    shown = [_fmt(r[label]) for r in rows[:8]]
    head = f"{', '.join(shown)}{' …' if len(rows) > 8 else ''} ({len(rows)} rows)."
    return f"{head} {facts_text(facts)}" if "measure" in facts else head
