"""Chart choice: code decides which charts are VALID for the data, the question's intent decides which one is shown first.

1. Profile every column: time, calendar number (month 1-12, hour), geography (country/city), category, identifier, measure,
   share (a % column), quartile (min/q1/median/q3/max).
2. List every chart that is correct for that shape (`alternatives`): the UI offers exactly those, a chat request like "show it
   as a pie" is accepted only if it is in the list, and the optional chart agent may only pick from it. So no chart can
   misrepresent the data (a donut of negative numbers, a line across unordered categories, a map without places).
3. Pick the default from the question's intent (trend, share, distribution, relationship, geography, concentration,
   ranking), falling back to the best chart for the shape, and say why in one line (`reason`).

Chart types: metric, bar, hbar, line, area, combo (bars + line on a second axis), donut, treemap, pareto (bars + cumulative
%), stacked_bar, grouped_bar, heatmap, scatter, bubble, histogram, box, map, table.

Returns {type, alternatives[], reason, x?, y[]?, series?, size?, label?, intent?}.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

NUMERIC = {"int", "float", "numeric"}
TEMPORAL = {"date", "timestamp"}
CALENDAR = re.compile(r"(^|_)(year|month|month_num|day|dow|weekday|day_of_week|hour|week|quarter)(_\w+)?$", re.I)
GEO = re.compile(r"(^|_)(country|countries|nation|city|state|region|province|territory)(_name)?$|^(billing|ship|shipping)_(country|city)$", re.I)
SHARE_COL = re.compile(r"(^|_)(pct|percent|percentage|share|ratio|proportion)($|_)", re.I)
QUARTILE = re.compile(r"^(min|q1|p25|median|p50|q3|p75|max)(_\w+)?$", re.I)
DATE_TEXT = re.compile(r"^\d{4}-\d{2}(-\d{2})?([ T][\d:.]+)?$|^\d{4}-Q[1-4]$")
ID_COL = re.compile(r"(^id$|_id$|_no$|_key$|_code$|^code$)", re.I)
SHARE_WORDS = ("share", "proportion", "percentage", "percent", "breakdown", "split", "composition")
CHART_TYPES = ("metric", "bar", "hbar", "line", "area", "combo", "donut", "treemap", "pareto", "stacked_bar", "grouped_bar", "heatmap",
               "scatter", "bubble", "histogram", "box", "map", "table")
ALIASES = {"pie": "donut", "doughnut": "donut", "column": "bar", "horizontal": "hbar", "horizontal bar": "hbar", "stacked": "stacked_bar",
           "grouped": "grouped_bar", "heat map": "heatmap", "kpi": "metric", "number": "metric", "histogram": "histogram",
           "distribution": "histogram", "trend": "line", "line": "line", "area": "area", "scatter": "scatter", "table": "table",
           "bar": "bar", "heatmap": "heatmap", "donut": "donut", "tree map": "treemap", "treemap": "treemap", "pareto": "pareto",
           "combo": "combo", "dual axis": "combo", "bubble": "bubble", "box": "box", "box plot": "box", "boxplot": "box",
           "map": "map", "world map": "map", "choropleth": "map"}
LABEL = {"metric": "Numbers", "bar": "Bars", "hbar": "Horizontal bars", "line": "Line", "area": "Area", "combo": "Bars + line",
         "donut": "Donut", "treemap": "Treemap", "pareto": "Pareto", "stacked_bar": "Stacked bars", "grouped_bar": "Grouped bars",
         "heatmap": "Heatmap", "scatter": "Scatter", "bubble": "Bubble", "histogram": "Histogram", "box": "Box plot", "map": "Map",
         "table": "Table"}

INTENTS: list[tuple[str, re.Pattern[str]]] = [
    ("relationship", re.compile(r"\b(versus|vs\.?|against|relationship|relate[sd]?|correlat\w*|compared? (to|with))\b", re.I)),
    ("distribution", re.compile(r"\b(distribution|distributed|spread|histogram|range of|variation|vary|varies|outliers?)\b", re.I)),
    ("concentration", re.compile(r"\b(concentrat\w*|pareto|cumulative|80/20|long tail|how much of)\b", re.I)),
    ("share", re.compile(r"\b(share|proportion|percentage|percent|breakdown|split|composition|part of|makes? up)\b|%", re.I)),
    ("geography", re.compile(r"\b(map|where|by (country|city|region|state|billing country|ship country)|per (country|city|region|state)|"
                             r"across (countries|regions)|each country)\b", re.I)),
    ("trend", re.compile(r"\b(trend|over time|per (month|year|week|day|quarter)|monthly|yearly|annual|weekly|daily|quarterly|"
                         r"by (month|year|week|day|quarter)|each (month|year)|growth|grew|grow|change over|timeline)\b", re.I)),
    ("ranking", re.compile(r"\b(top|most|least|highest|lowest|best|worst|rank\w*|largest|smallest|biggest|fewest)\b", re.I)),
]
PREFER = {"trend": ["combo", "line", "area"], "share": ["donut", "treemap", "pareto", "stacked_bar"],
          "distribution": ["histogram", "box"], "relationship": ["scatter", "bubble"], "geography": ["map", "hbar", "treemap"],
          "concentration": ["pareto", "treemap", "hbar"], "ranking": ["bar", "hbar"]}
WHY = {"metric": "a single value reads best as a number", "bar": "compares values across categories",
       "hbar": "compares many or long-named categories", "line": "shows how the values change over time",
       "area": "shows how the values change over time", "combo": "two measures on different scales, each on its own axis",
       "donut": "shows each part's share of the whole", "treemap": "shows each part's share when there are many parts",
       "pareto": "ranks the items and shows how fast the total accumulates", "stacked_bar": "shows parts of each total",
       "grouped_bar": "compares several measures side by side", "heatmap": "shows a measure across two dimensions at once",
       "scatter": "shows how two measures relate", "bubble": "relates two measures, with a third as the bubble size",
       "histogram": "shows how the values are distributed", "box": "compares the spread of values between groups",
       "map": "shows the measure by place", "table": "the data has no shape a chart would show better"}


@dataclass
class Col:
    i: int
    name: str
    role: str        # time | calendar | geo | category | id | measure | share | quartile


def intent_of(question: str) -> str | None:
    for name, pat in INTENTS:
        if pat.search(question or ""):
            return name
    return None


def _distinct(rows: list[list[Any]], i: int) -> int:
    return len({r[i] for r in rows})


def profile(columns: list[str], types: list[str], rows: list[list[Any]]) -> list[Col]:
    out: list[Col] = []
    for i, (name, t) in enumerate(zip(columns, types, strict=False)):
        calendar = (bool(CALENDAR.search(name)) and t in NUMERIC and _distinct(rows, i) <= 60
                    and all(r[i] is None or float(r[i]).is_integer() for r in rows))
        texts = [str(r[i]) for r in rows if r[i] is not None]
        if t in TEMPORAL or (t not in NUMERIC and texts and all(DATE_TEXT.match(v) for v in texts)):
            role = "time"          # also '2011-01' / '2011-01-05' text from to_char(): ordered time, not categories
        elif calendar:
            role = "calendar"
        elif ID_COL.search(name):
            role = "id"
        elif t in NUMERIC:
            role = "quartile" if QUARTILE.match(name) else "share" if SHARE_COL.search(name) else "measure"
        elif GEO.search(name):
            role = "geo"
        else:
            role = "category"
        out.append(Col(i, name, role))
    return out


def _scale_gap(rows: list[list[Any]], a: int, b: int) -> float:
    """How many times larger one measure's typical value is than the other's (revenue vs order count: ~1000x)."""
    def mag(i: int) -> float:
        vals = sorted(abs(float(r[i])) for r in rows if isinstance(r[i], (int, float)) and not isinstance(r[i], bool))
        return vals[len(vals) // 2] if vals else 0.0
    x, y = mag(a), mag(b)
    return max(x, y) / max(min(x, y), 1e-9) if x and y else 1.0


def chart_options(columns: list[str], types: list[str], rows: list[list[Any]]) -> dict[str, Any]:
    """Every valid chart for this result, the encoding, and the best chart for the shape alone."""
    if not rows or not columns:
        return {"default": "table", "alternatives": ["table"]}
    cols = profile(columns, types, rows)
    dims = [c for c in cols if c.role in ("time", "calendar", "geo", "category", "id")]
    nums = [c for c in cols if c.role in ("measure", "share")]
    quart = [c for c in cols if c.role == "quartile"]
    if len(nums) == 2 and sorted(c.role for c in nums) == ["measure", "share"]:
        nums = [c for c in nums if c.role == "measure"]     # revenue + its share of the total: one quantity; a donut shows the %
    labels = [c for c in dims if c.role != "id"] or dims
    if len(labels) >= 2 and all(_distinct(rows, c.i) == len(rows) for c in labels):
        # several labels for the same entity (stock_code + description, one row each): keep the most readable one
        labels = [max(labels, key=lambda c: sum(len(str(r[c.i])) for r in rows))]
    elif len(labels) >= 2:
        labels = [c for c in labels if c.role != "id"] or labels
    dims = labels
    nonneg = all((r[c.i] or 0) >= 0 for r in rows for c in nums)

    if len(rows) == 1 and nums and len(nums) <= 6 and not quart:
        return {"default": "metric", "alternatives": ["metric", "table"], "y": [c.name for c in nums]}
    if len(dims) == 1 and len(quart) >= 3:          # precomputed min / q1 / median / q3 / max per group
        return {"default": "box", "alternatives": ["box", "table"], "x": dims[0].name, "y": [c.name for c in quart], "box": "quartiles"}
    if len(dims) == 1 and len(nums) == 1 and len(rows) >= 20 and _distinct(rows, dims[0].i) <= 20 \
            and _distinct(rows, dims[0].i) * 3 <= len(rows) and dims[0].role in ("category", "geo"):
        # raw values with a repeated group (track length per genre, one row per track): a distribution per group
        return {"default": "box", "alternatives": ["box", "table"], "x": dims[0].name, "y": [nums[0].name], "box": "raw"}
    if len(dims) == 1 and nums and len(rows) <= 200:
        d0 = dims[0]
        x, ys = d0.name, [c.name for c in nums[:4]]
        temporal = d0.role in ("time", "calendar")
        alts: list[str] = []
        out: dict[str, Any] = {"x": x, "y": ys}
        if temporal:
            if len(ys) == 2 and _scale_gap(rows, nums[0].i, nums[1].i) > 8:
                alts = ["combo", "line", "bar"]
            else:
                alts = ["line", "area", "bar"]
                if len(ys) == 2:
                    alts.append("combo")
        else:
            alts = ["bar", "hbar"]
            if len(ys) == 1 and nonneg:
                if len(rows) >= 3:
                    alts.append("treemap")
                if len(rows) >= 5:
                    alts.append("pareto")
                if len(rows) <= 8:
                    alts.append("donut")
            if len(ys) == 2:
                gap = _scale_gap(rows, nums[0].i, nums[1].i)
                alts += ["combo", "scatter"] if gap > 8 else ["grouped_bar", "combo", "scatter"]
            if len(ys) >= 3:
                alts += ["bubble", "grouped_bar", "scatter"] if len(rows) >= 5 else ["grouped_bar"]
                out["size"] = ys[2]
            if len(ys) >= 2 and len(rows) >= 5:
                out["label"] = x
            if d0.role == "geo":
                alts.insert(2, "map")
        alts.append("table")
        default = alts[0]
        if not temporal and len(ys) >= 2 and len(rows) > 25:
            default = "bubble" if "bubble" in alts else "scatter"      # 50 products x 2 measures: points, not 100 bars
        return {"default": default, "alternatives": list(dict.fromkeys(alts)), **out}
    if len(dims) == 2 and nums and len(rows) <= 2000:
        a, b = dims
        ta, tb = a.role in ("time", "calendar"), b.role in ("time", "calendar")
        if tb and not ta:
            a, b = b, a
        elif not ta and not tb and _distinct(rows, a.i) < _distinct(rows, b.i):
            a, b = b, a
        n_series = _distinct(rows, b.i)
        temporal = a.role in ("time", "calendar")
        alts = []
        if n_series <= 10:
            alts += ["line", "area", "stacked_bar", "grouped_bar"] if temporal else ["stacked_bar", "grouped_bar"]
        alts += ["heatmap", "table"]
        default = alts[0]
        if a.role != "time" and n_series > 6:            # weekday x hour: a grid reads better than 10 lines
            default = "heatmap"
        return {"default": default, "alternatives": alts, "x": a.name, "y": [nums[0].name], "series": b.name}
    if not dims and len(nums) >= 2 and len(rows) >= 5:
        alts = ["scatter", "bubble", "table"] if len(nums) >= 3 else ["scatter", "table"]
        return {"default": "scatter", "alternatives": alts, "x": nums[0].name, "y": [nums[1].name],
                **({"size": nums[2].name} if len(nums) >= 3 else {})}
    if len(nums) == 1 and len(rows) >= 10 and (not dims or _distinct(rows, dims[0].i) == len(rows)):
        return {"default": "histogram", "alternatives": ["histogram", "box", "table"], "x": nums[0].name, "y": [nums[0].name], "box": "raw"}
    return {"default": "table", "alternatives": ["table"]}


def normalise_type(requested: str | None) -> str | None:
    if not requested:
        return None
    r = requested.strip().lower().replace("-", " ").replace("_", " ")
    if r in ALIASES:
        return ALIASES[r]
    r = r.replace(" chart", "").replace(" graph", "").replace(" plot", "").strip()
    return ALIASES.get(r) or (r.replace(" ", "_") if r.replace(" ", "_") in CHART_TYPES else None)


def reason_for(t: str, intent: str | None, opt: dict[str, Any]) -> str:
    base = WHY.get(t, "")
    lead = {"trend": "The question asks about change over time", "share": "The question asks about shares of a whole",
            "distribution": "The question asks how values are spread", "relationship": "The question compares two measures",
            "geography": "The question is about places", "concentration": "The question asks how concentrated the total is",
            "ranking": "The question asks for a ranking"}.get(intent or "")
    return f"{LABEL.get(t, t)}: {base}" + (f" ({lead.lower()})." if lead and t in PREFER.get(intent or "", []) else ".")


def choose_chart(columns: list[str], types: list[str], rows: list[list[Any]], question: str = "", prefer: str | None = None) -> dict[str, Any]:
    opt = chart_options(columns, types, rows)
    alts: list[str] = opt["alternatives"]
    t = opt["default"]
    intent = intent_of(question)
    want = normalise_type(prefer)
    if want and want in alts:
        t = want
    elif intent and t not in ("metric", "box"):
        prefs = [p for p in PREFER.get(intent, []) if p in alts]
        if intent == "share" and "donut" in prefs and len(rows) > 8:
            prefs.remove("donut")
        if prefs:
            t = prefs[0]
    if t == "bar" and opt.get("x"):
        xi = columns.index(opt["x"])
        labels = [str(r[xi]) for r in rows]
        if len(rows) > 12 or (labels and sum(map(len, labels)) / len(labels) > 16):
            t = "hbar"            # long product names / many categories read better horizontally
    reason = f"{LABEL.get(t, t)}: as you asked." if want and want == t else reason_for(t, intent, opt)
    out: dict[str, Any] = {"type": t, "alternatives": alts, "reason": reason}
    if intent:
        out["intent"] = intent
    for k in ("x", "y", "series", "size", "label", "box"):
        if opt.get(k) is not None:
            out[k] = opt[k]
    if want and want not in alts:
        out["requested_unavailable"] = want
    return out


REVISUALIZE = re.compile(
    r"\b(as|into|in|to|use|using|show|make|draw|plot|switch|change|turn|display)\b.{0,30}?\b"
    r"(pie|donut|doughnut|line|bar|horizontal bar|stacked|grouped|area|scatter|histogram|heat ?map|tree ?map|pareto|combo|bubble|"
    r"box ?plot|box|world map|map|table)\b(\s*(chart|graph|plot))?", re.I)


def revisualize_request(message: str) -> str | None:
    """'show that as a pie chart' -> 'donut'. Only short messages that are clearly about the chart, not new questions."""
    if len(message.split()) > 12:
        return None
    m = REVISUALIZE.search(message)
    return normalise_type(m.group(2)) if m else None
