"""Computed insights: the interpretation of a result, done in code so every number in it is right.

The model may only repeat numbers that are in the result or computed here (summary_guard), so whatever an answer should
*mean* (shares, gaps, changes, ratios, incomplete periods) has to be computed here first:

  ranking        the top N's share of the whole (a second read-only query for the total without the LIMIT), the leader's
                 share and its lead over second place, how much the top 3 hold
  trend          change from the first to the last complete period, peak and low, biggest rise and drop
  incomplete     the first or last period isn't complete in the data (retail's December 2011 ends on the 9th): it's flagged,
                 and left out of the change, the low and the moves, so a partial month never reads as a collapse
  two measures   ratio (revenue per order) overall and for the leader; whether they move together (only with 8+ rows)
  two dims       which series leads and its share
  distribution   median, 90th percentile, how far the largest value is from the median
  caveats        a large share of rows without a label (guest customers)

Each insight is {kind, text, numbers, how, caveat}; `how` says how it was calculated (shown in the UI on hover).
"""
from __future__ import annotations

import math
import re
import statistics
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from .charts import profile
from .summary_guard import is_identifier

NUMERIC = {"int", "float", "numeric"}
NON_ADDITIVE = re.compile(r"(^|_)(avg|average|mean|median|rate|ratio|pct|percent|percentage|share|price|per|min|max|q1|q3|p\d+)($|_)", re.I)
COUNT_LIKE = re.compile(r"(^|_)(count|counts|n|num|number|orders?|invoices?|customers?|quantity|qty|units|items|tracks|transactions)($|_)", re.I)
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


@dataclass
class Insight:
    kind: str
    text: str
    numbers: list[float] = field(default_factory=list)
    how: str = ""
    caveat: bool = False
    weight: int = 0

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("weight")
        return d


def human(c: str) -> str:
    return c.replace("_", " ")


def fmt(v: float) -> str:
    if abs(v) >= 100:
        return f"{v:,.0f}"
    return f"{v:,.2f}".rstrip("0").rstrip(".") if not float(v).is_integer() else f"{int(v):,}"


def pct(v: float) -> float:
    return round(v, 1)


def _num(v: Any) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(float(v)) else None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _label(v: Any) -> str:
    return "(none)" if v is None else str(v)


# ---------------------------------------------------------------- periods
def _as_date(v: Any) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v or "")
    m = re.match(r"^(\d{4})-(\d{2})(?:-(\d{2}))?", s)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3) or 1))
        except ValueError:
            return None
    m = re.match(r"^(\d{4})-Q([1-4])$", s)
    if m:
        return date(int(m.group(1)), 3 * int(m.group(2)) - 2, 1)
    return None


def _add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, 1)


def periods(name: str, role: str, values: list[Any]) -> tuple[str, list[tuple[date, date]]] | None:
    """Granularity and [start, end) of each period, or None when the values aren't recognisable periods."""
    if role == "calendar":
        if re.search(r"month", name, re.I) and all((_num(v) or 0) in range(1, 13) and float(_num(v) or 0).is_integer() for v in values):
            # month numbers without a year (WHERE year = 1997 ... GROUP BY month): ordered, but no dates to check coverage
            return "month_of_year", [(date(2000, int(_num(v) or 1), 1), _add_months(date(2000, int(_num(v) or 1), 1), 1)) for v in values]
        if re.search(r"year", name, re.I) and all(isinstance(_num(v), float) and 1900 <= (_num(v) or 0) <= 2100 for v in values):
            return "year", [(date(int(_num(v) or 0), 1, 1), date(int(_num(v) or 0) + 1, 1, 1)) for v in values]
        return None
    ds = [_as_date(v) for v in values]
    if not ds or any(d is None for d in ds) or len(ds) < 2:
        return None
    dd = sorted(d for d in ds if d is not None)
    gaps = [(b - a).days for a, b in zip(dd, dd[1:], strict=False) if b != a]
    if not gaps:
        return None
    g = min(gaps)
    starts = [d for d in ds if d is not None]
    if all(d.day == 1 for d in dd) and 28 <= g <= 31:
        return "month", [(d, _add_months(d, 1)) for d in starts]
    if all(d.day == 1 for d in dd) and 89 <= g <= 92:
        return "quarter", [(d, _add_months(d, 3)) for d in starts]
    if all(d.day == 1 and d.month == 1 for d in dd) and 365 <= g <= 366:
        return "year", [(d, date(d.year + 1, 1, 1)) for d in starts]
    if g == 7:
        return "week", [(d, d + timedelta(days=7)) for d in starts]
    if g == 1:
        return "day", [(d, d + timedelta(days=1)) for d in starts]
    return None


def period_name(gran: str, start: date) -> str:
    if gran == "year":
        return str(start.year)
    if gran == "month":
        return f"{MONTHS[start.month - 1]} {start.year}"
    if gran == "month_of_year":
        return MONTHS[start.month - 1]
    if gran == "quarter":
        return f"Q{(start.month - 1) // 3 + 1} {start.year}"
    return start.isoformat()


# ---------------------------------------------------------------- main
def compute_insights(columns: list[str], types: list[str], rows: list[list[Any]], *, scope: dict[str, Any] | None = None,
                     coverage: dict[str, Any] | None = None, additive: set[str] | None = None, limit: int = 6) -> list[Insight]:
    """scope: {"count": groups without the LIMIT, "totals": {measure: total without the LIMIT}} (only for a cut-off ranking).
    coverage: {"min": date, "max": date, "column": name}: the span of the dates the query read.
    additive: measures that may be summed (SUM/COUNT); shares are only computed for those."""
    if not rows or not columns:
        return []
    cols = profile(columns, types, rows)
    measures = [c for c in cols if c.role == "measure" and not is_identifier(c.name)]
    if additive is None:
        additive = {c.name for c in measures if not NON_ADDITIVE.search(c.name)}
    dims = [c for c in cols if c.role in ("time", "calendar", "geo", "category", "id")]
    labels = [c for c in dims if c.role != "id"] or dims
    out: list[Insight] = []
    count = (scope or {}).get("count")
    if count and count > len(rows):
        # seen live: "List the superheroes" showed 500 names as "(500 rows)" while there are 750
        what = human(labels[0].name) if labels else "rows"
        out.append(Insight("cut_off", f"Showing {len(rows):,} of {count:,} ({what}): the row limit cut the list.",
                           [float(len(rows)), float(count)], "rows returned vs count(*) of the same query without its LIMIT",
                           caveat=True, weight=95))
    if not measures:
        return out
    m = measures[0]
    temporal = [c for c in labels if c.role in ("time", "calendar")]
    others = [c for c in labels if c.role not in ("time", "calendar")]

    if len(rows) == 1:
        if scope and m.name in (scope.get("totals") or {}) and scope["totals"][m.name]:
            v, tot = _num(rows[0][m.i]), scope["totals"][m.name]
            if v is not None:
                p = pct(100 * v / tot)
                lab = f"{_label(rows[0][labels[0].i])} " if labels else "This "
                out.append(Insight("share_of_scope", f"{lab}is {p}% of all {human(m.name)} ({fmt(v)} of {fmt(tot)}).",
                                   [p, v, tot], f"{human(m.name)} ÷ total {human(m.name)} without the LIMIT", weight=90))
        return out

    if temporal and len(labels) == 1:
        out += _trend(temporal[0], m, rows, coverage)
    elif temporal and others and len(labels) == 2:
        out += _two_dims(temporal[0], others[0], m, rows, m.name in additive)
    elif len(labels) == 2:
        out += _two_dims(labels[0], labels[1], m, rows, m.name in additive)
    elif labels:
        out += _ranking(labels[0], m, rows, scope, m.name in additive)
        if len(measures) >= 2:
            out += _two_measures(labels[0], measures[0], measures[1], rows)
    elif len(rows) >= 10:
        out += _distribution(m, rows)
    if labels:
        out += _missing_labels(labels[0], m, rows, m.name in additive)
    out.sort(key=lambda x: -x.weight)
    return out[:limit]


def _ranking(lab, m, rows, scope, additive: bool) -> list[Insight]:
    vals: list[tuple[str, float]] = [(k, v) for k, v in ((_label(r[lab.i]), _num(r[m.i])) for r in rows) if v is not None]
    if len(vals) < 2:
        return []
    srt = sorted(vals, key=lambda x: -x[1])
    out: list[Insight] = []
    shown = sum(v for _, v in srt)
    mm = human(m.name)
    nonneg = all(v >= 0 for _, v in srt)
    total = (scope or {}).get("totals", {}).get(m.name) if additive else None
    count = (scope or {}).get("count")
    if additive and nonneg and total and count and count > len(srt) and total > 0:
        p = pct(100 * shown / total)
        out.append(Insight("share_of_scope", f"The {len(srt)} shown make up {p}% of all {mm} ({fmt(shown)} of {fmt(total)}, "
                                             f"across {count:,} {human(lab.name)} values in total).",
                           [p, shown, total, float(count)], f"sum of the {len(srt)} rows ÷ total without the LIMIT", weight=90))
        lead_base, base_name = total, f"all {mm}"
    elif additive and nonneg and shown > 0:
        lead_base, base_name = shown, (f"the {mm}" if mm.lower().startswith("total ") else f"the total {mm}")
    else:
        lead_base, base_name = None, ""
    (k1, v1), (k2, v2) = srt[0], srt[1]
    if lead_base:
        p = pct(100 * v1 / lead_base)
        if p >= 1:
            out.append(Insight("leader_share", f"{k1} accounts for {p}% of {base_name}.", [p, v1], f"{k1} ÷ {base_name}", weight=85))
    if v2 > 0 and v1 > v2:
        g = pct(100 * (v1 - v2) / v2)
        out.append(Insight("leader_gap", f"{k1} leads with {fmt(v1)}, {g}% ahead of {k2} ({fmt(v2)}).", [g, v1, v2],
                           f"({k1} − {k2}) ÷ {k2}", weight=70))
    if additive and nonneg and len(srt) >= 6 and lead_base:
        top3 = sum(v for _, v in srt[:3])
        p = pct(100 * top3 / lead_base)
        out.append(Insight("top3_share", f"The top 3 ({', '.join(k for k, _ in srt[:3])}) account for {p}% of {base_name}.",
                           [p, top3], f"sum of the top 3 ÷ {base_name}", weight=60))
    return out


def _trend(t, m, rows, coverage) -> list[Insight]:
    per = periods(t.name, t.role, [r[t.i] for r in rows])
    mm = human(m.name)
    if per is None:
        return []
    gran, spans = per
    data: list[tuple[date, date, float]] = sorted(
        ((s, e, v) for (s, e), v in zip(spans, (_num(r[m.i]) for r in rows), strict=False) if v is not None), key=lambda x: x[0])
    if len(data) < 2:
        return []
    out: list[Insight] = []
    partial: set[date] = set()
    lo_d, hi_d = (coverage or {}).get("min"), (coverage or {}).get("max")
    if gran == "month_of_year":            # placeholder dates: never compared with the data's real span
        lo_d = hi_d = None
    if isinstance(hi_d, datetime):
        hi_d = hi_d.date()
    if isinstance(lo_d, datetime):
        lo_d = lo_d.date()
    s_last, e_last, v_last = data[-1]
    if isinstance(hi_d, date) and s_last <= hi_d < e_last - timedelta(days=1):
        partial.add(s_last)
        days = (hi_d - s_last).days + 1
        out.append(Insight("partial_period", f"{period_name(gran, s_last)} is incomplete: the data ends on {hi_d.isoformat()} "
                                             f"({days} days of the {gran}), so its {mm} ({fmt(v_last)}) isn't comparable with a full {gran}.",
                           [v_last, float(days)], f"last date in the data vs the end of the {gran}", caveat=True, weight=100))
    s_first, _, v_first = data[0]
    if isinstance(lo_d, date) and s_first < lo_d < data[0][1]:
        partial.add(s_first)
        out.append(Insight("partial_period", f"{period_name(gran, s_first)} is incomplete: the data starts on {lo_d.isoformat()}, "
                                             f"so its {mm} ({fmt(v_first)}) covers only part of the {gran}.",
                           [v_first], f"first date in the data vs the start of the {gran}", caveat=True, weight=99))
    full = [(s, v) for s, _, v in data if s not in partial]
    if len(full) >= 2:
        (s0, v0), (sn, vn) = full[0], full[-1]
        if v0:
            chg = pct(100 * (vn - v0) / abs(v0))
            note = " (complete periods only)" if partial else ""
            out.append(Insight("trend_change", f"{mm.capitalize()} went from {fmt(v0)} in {period_name(gran, s0)} to {fmt(vn)} in "
                                               f"{period_name(gran, sn)}: {'+' if chg > 0 else ''}{chg}%{note}.", [chg, v0, vn],
                               f"(last − first) ÷ first, over complete {gran}s", weight=80))
        hi = max(full, key=lambda x: x[1])
        lo = min(full, key=lambda x: x[1])
        if hi[0] != lo[0]:
            out.append(Insight("peak", f"Peak: {period_name(gran, hi[0])} with {fmt(hi[1])}; lowest: {period_name(gran, lo[0])} "
                                       f"with {fmt(lo[1])}{' (complete periods only)' if partial else ''}.", [hi[1], lo[1]],
                               f"highest and lowest complete {gran}", weight=65))
        moves = [(a, b, 100 * (vb - va) / abs(va)) for (a, va), (b, vb) in zip(full, full[1:], strict=False) if va]
        if len(moves) >= 2:
            up = max(moves, key=lambda x: x[2])
            dn = min(moves, key=lambda x: x[2])
            parts = []
            if up[2] > 0:
                parts.append(f"the biggest rise was {period_name(gran, up[0])} → {period_name(gran, up[1])} (+{pct(up[2])}%)")
            if dn[2] < 0:
                parts.append(f"the biggest drop {period_name(gran, dn[0])} → {period_name(gran, dn[1])} ({pct(dn[2])}%)")
            if parts:
                txt = "; ".join(parts)
                out.append(Insight("biggest_move", txt[0].upper() + txt[1:] + ".", [pct(up[2]), pct(dn[2])],
                                   f"change between consecutive complete {gran}s", weight=55))
    return out


def _two_measures(lab, a, b, rows) -> list[Insight]:
    pairs: list[tuple[str, float, float]] = [
        (k, x, y) for k, x, y in ((_label(r[lab.i]), _num(r[a.i]), _num(r[b.i])) for r in rows) if x is not None and y is not None]
    out: list[Insight] = []
    if len(pairs) < 2:
        return out
    if COUNT_LIKE.search(a.name) and not COUNT_LIKE.search(b.name):     # always "revenue per order", never "orders per revenue"
        a, b = b, a
        pairs = [(k, y, x) for k, x, y in pairs]
    per = re.sub(r"(^|\s)(count|number of|num|total|n)(\s|$)", " ", human(b.name)).strip() or human(b.name)
    per = per[:-1] if per.endswith("s") and not per.endswith("ss") else per
    sx, sy = sum(x for _, x, _ in pairs), sum(y for _, _, y in pairs)
    if sy and not NON_ADDITIVE.search(a.name) and not NON_ADDITIVE.search(b.name):
        r = sx / sy
        lead = max(pairs, key=lambda p: p[1])
        txt = f"Overall {human(a.name)} per {per}: {fmt(r)}"
        nums = [r]
        if lead[2]:
            lr = lead[1] / lead[2]
            txt += f"; {lead[0]}: {fmt(lr)}"
            nums.append(lr)
        out.append(Insight("ratio", txt + ".", nums, f"{human(a.name)} ÷ {human(b.name)}", weight=60))
    if len(pairs) >= 8:
        xs, ys = [x for _, x, _ in pairs], [y for _, _, y in pairs]
        if statistics.pstdev(xs) and statistics.pstdev(ys):
            rr = statistics.correlation(xs, ys)
            strength = "strongly" if abs(rr) >= 0.7 else "moderately" if abs(rr) >= 0.4 else "only weakly"
            direction = "together" if rr >= 0 else "in opposite directions"
            out.append(Insight("correlation", f"{human(a.name).capitalize()} and {human(b.name)} move {direction} {strength} across "
                                              f"{human(lab.name)} values (correlation {rr:.2f}); that is a pattern, not a cause.",
                               [round(rr, 2)], "Pearson correlation over the rows", weight=55))
    return out


def _two_dims(x, s, m, rows, additive: bool) -> list[Insight]:
    if not additive:
        return []
    tot: dict[str, float] = {}
    for r in rows:
        v = _num(r[m.i])
        if v is not None:
            tot[_label(r[s.i])] = tot.get(_label(r[s.i]), 0.0) + v
    total = sum(tot.values())
    if len(tot) < 2 or total <= 0 or any(v < 0 for v in tot.values()):
        return []
    k, v = max(tot.items(), key=lambda kv: kv[1])
    p = pct(100 * v / total)
    return [Insight("series_leader", f"{k} accounts for {p}% of the {human(m.name)} shown ({fmt(v)} of {fmt(total)}).", [p, v, total],
                    f"{k}'s sum ÷ sum of all rows", weight=70)]


def _distribution(m, rows) -> list[Insight]:
    vals = sorted(v for r in rows if (v := _num(r[m.i])) is not None)
    if len(vals) < 10:
        return []
    med = statistics.median(vals)
    p90 = vals[min(len(vals) - 1, math.ceil(0.9 * len(vals)) - 1)]
    txt = f"Median {human(m.name)}: {fmt(med)}; 90% of values are at or below {fmt(p90)}"
    nums = [med, p90]
    if med > 0 and vals[-1] / med >= 3:
        k = round(vals[-1] / med, 1)
        txt += f"; the largest ({fmt(vals[-1])}) is {k}× the median"
        nums += [vals[-1], k]
    return [Insight("distribution", txt + ".", nums, "median and 90th percentile of the rows", weight=60)]


def _missing_labels(lab, m, rows, additive: bool) -> list[Insight]:
    if not additive:
        return []
    vals = [(r[lab.i], _num(r[m.i])) for r in rows]
    total = sum(v for _, v in vals if v is not None and v > 0)
    none = sum(v for k, v in vals if k is None and v is not None and v > 0)
    if total and none / total >= 0.05:
        p = pct(100 * none / total)
        return [Insight("missing_label", f"{p}% of the {human(m.name)} shown has no {human(lab.name)} (the empty row): it is one group "
                                         "of unidentified records, not a single entity.", [p, none], f"empty {human(lab.name)} ÷ total",
                        caveat=True, weight=75)]
    return []


def insights_text(items: list[dict[str, Any]]) -> str:
    return "\n".join(f"- {i['text']}" for i in items)


def allowed_numbers(items: list[dict[str, Any]]) -> list[float]:
    return [float(n) for i in items for n in i.get("numbers", []) if isinstance(n, (int, float))]
