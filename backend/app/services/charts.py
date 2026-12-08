"""Deterministic chart choice from the result's SHAPE: no model decides the encoding, so charts can't misrepresent the data.

Returns {type, x, y[], series?, alternatives[]}. `alternatives` lists every chart type that is valid for this shape; the UI
offers exactly those in its switcher, and a chat request like "show it as a pie" is accepted only if it is in the list.

Shapes handled:
- one row of numbers -> metric tiles
- one dimension + numbers -> bar / horizontal bar / line / area / donut
- two dimensions + one number (long format, e.g. month, country, revenue) -> multi-line / stacked bar / heatmap, with the
  low-cardinality dimension as the series (the UI pivots it)
- two or more numbers, no dimension -> scatter;  one number over many rows -> histogram
"""
from __future__ import annotations

import re
from typing import Any

NUMERIC = {"int", "float", "numeric"}
TEMPORAL = {"date", "timestamp"}
CALENDAR = re.compile(r"^(year|month|month_num|day|dow|weekday|day_of_week|hour|week|quarter)(_\w+)?$", re.I)
SHARE_WORDS = ("share", "proportion", "percentage", "percent", "breakdown", "split", "composition")
CHART_TYPES = ("metric", "bar", "hbar", "line", "area", "donut", "stacked_bar", "grouped_bar", "heatmap", "scatter", "histogram", "table")
ALIASES = {"pie": "donut", "doughnut": "donut", "column": "bar", "horizontal": "hbar", "horizontal bar": "hbar", "stacked": "stacked_bar",
           "grouped": "grouped_bar", "heat map": "heatmap", "kpi": "metric", "number": "metric", "histogram": "histogram",
           "distribution": "histogram", "trend": "line", "line": "line", "area": "area", "scatter": "scatter", "table": "table",
           "bar": "bar", "heatmap": "heatmap", "donut": "donut"}


def _distinct(rows: list[list[Any]], i: int) -> int:
    return len({r[i] for r in rows})


def _roles(columns: list[str], types: list[str], rows: list[list[Any]]) -> tuple[list[int], list[int]]:
    """(dimension columns, measure columns). Small-integer calendar columns (hour, weekday, month) are dimensions."""
    dims: list[int] = []
    nums: list[int] = []
    for i, t in enumerate(types):
        # hour / weekday / month numbers (EXTRACT returns 9.0, so check the values, not just the type) are dimensions
        calendar_int = (bool(CALENDAR.match(columns[i])) and t in NUMERIC and _distinct(rows, i) <= 60
                        and all(r[i] is None or float(r[i]).is_integer() for r in rows))
        is_id = columns[i].lower().endswith("_id")
        (nums if t in NUMERIC and not calendar_int and not is_id else dims).append(i)
    return dims, nums


def chart_options(columns: list[str], types: list[str], rows: list[list[Any]]) -> dict[str, Any]:
    """Every valid chart for this result, plus the default encoding (x, y, series) and a default type."""
    if not rows or not columns:
        return {"default": "table", "alternatives": ["table"]}
    dims, nums = _roles(columns, types, rows)
    if len(dims) >= 2 and all(_distinct(rows, i) == len(rows) for i in dims):
        # several labels for the same entity (stock_code + description, one row each): not a 2-D breakdown.
        # Keep the most readable one (longest text) as the single dimension.
        dims = [max(dims, key=lambda i: sum(len(str(r[i])) for r in rows))]
    nonneg = all((r[i] or 0) >= 0 for r in rows for i in nums)
    if len(rows) == 1 and nums and len(nums) <= 6:
        return {"default": "metric", "alternatives": ["metric", "table"], "y": [columns[i] for i in nums]}
    if len(dims) == 1 and nums and len(rows) <= 200:
        x = columns[dims[0]]
        ys = [columns[i] for i in nums[:4]]
        temporal = types[dims[0]] in TEMPORAL or bool(CALENDAR.match(x))
        alts = ["line", "area", "bar"] if temporal else ["bar", "hbar"]
        if not temporal and len(ys) > 1:
            alts += ["grouped_bar", "stacked_bar"]
        if len(ys) == 1 and len(rows) <= 12 and nonneg:
            alts.append("donut")
        alts.append("table")
        return {"default": alts[0], "alternatives": alts, "x": x, "y": ys}
    if len(dims) == 2 and len(nums) >= 1 and len(rows) <= 2000:
        a, b = dims
        # series = the dimension with fewer distinct values; x = the temporal / larger one
        ta, tb = types[a] in TEMPORAL or CALENDAR.match(columns[a]), types[b] in TEMPORAL or CALENDAR.match(columns[b])
        if tb and not ta:
            a, b = b, a
        elif not ta and not tb and _distinct(rows, a) < _distinct(rows, b):
            a, b = b, a
        x, series, y = columns[a], columns[b], columns[nums[0]]
        n_series = _distinct(rows, b)
        temporal = types[a] in TEMPORAL or bool(CALENDAR.match(x))
        alts = []
        if n_series <= 10:
            alts += ["line", "area", "stacked_bar"] if temporal else ["stacked_bar", "grouped_bar"]
        alts += ["heatmap", "table"]
        default = alts[0]
        if types[a] not in TEMPORAL and n_series > 6:      # e.g. weekday x hour: a grid reads better than 10 lines
            default = "heatmap"
        return {"default": default, "alternatives": alts, "x": x, "y": [y], "series": series}
    if not dims and len(nums) >= 2 and len(rows) >= 5:
        return {"default": "scatter", "alternatives": ["scatter", "table"], "x": columns[nums[0]], "y": [columns[nums[1]]]}
    if len(nums) == 1 and len(rows) >= 10 and (not dims or _distinct(rows, dims[0]) == len(rows)):
        return {"default": "histogram", "alternatives": ["histogram", "table"], "x": columns[nums[0]], "y": [columns[nums[0]]]}
    return {"default": "table", "alternatives": ["table"]}


def normalise_type(requested: str | None) -> str | None:
    if not requested:
        return None
    r = requested.strip().lower().replace("-", " ").replace("_", " ")
    if r in ALIASES:
        return ALIASES[r]
    r = r.replace(" chart", "").replace(" graph", "").strip()
    return ALIASES.get(r) or (r.replace(" ", "_") if r.replace(" ", "_") in CHART_TYPES else None)


def choose_chart(columns: list[str], types: list[str], rows: list[list[Any]], question: str = "", prefer: str | None = None) -> dict[str, Any]:
    opt = chart_options(columns, types, rows)
    alts: list[str] = opt["alternatives"]
    t = opt["default"]
    want = normalise_type(prefer)
    if want and want in alts:
        t = want
    elif any(w in question.lower() for w in SHARE_WORDS) and "donut" in alts:
        t = "donut"
    elif t == "bar" and opt.get("x"):
        xi = columns.index(opt["x"])
        labels = [str(r[xi]) for r in rows]
        if len(rows) > 12 or (labels and sum(map(len, labels)) / len(labels) > 16):
            t = "hbar"            # long product names / many categories read better horizontally
    out: dict[str, Any] = {"type": t, "alternatives": alts}
    for k in ("x", "y", "series"):
        if opt.get(k) is not None:
            out[k] = opt[k]
    if want and want not in alts:
        out["requested_unavailable"] = want
    return out


REVISUALIZE = re.compile(
    r"\b(as|into|in|to|use|using|show|make|draw|plot|switch|change|turn|display)\b.{0,30}?\b"
    r"(pie|donut|doughnut|line|bar|horizontal bar|stacked|grouped|area|scatter|histogram|heat ?map|table)\b(\s*(chart|graph|plot))?", re.I)


def revisualize_request(message: str) -> str | None:
    """'show that as a pie chart' -> 'donut'. Only short messages that are clearly about the chart, not new questions."""
    if len(message.split()) > 12:
        return None
    m = REVISUALIZE.search(message)
    return normalise_type(m.group(2)) if m else None
