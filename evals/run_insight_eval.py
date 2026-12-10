"""Evaluate interpretation: does an answer state the insights a good analyst would, without inventing numbers?

  python evals/run_insight_eval.py --file insights.jsonl --label before
  python evals/run_insight_eval.py --file analyses.jsonl --label before [--mode analysis]

Each case has a question and what a good answer should say ("expect"):
  unit pct|value + gold  a number computed live from the database (any of several gold queries counts; the agent may
                         reasonably pick a different revenue definition or grouping). A pct matches within 0.6 points,
                         a value within 1% (numbers like 9.8k / 1.2M / £1.2 million are read as such).
  pattern                a regex for a qualitative finding (December 2011 is a partial month; Rock is the top genre).
Text scored: everything a reader sees as the answer: summary, key findings, computed insights, and for an analysis the
report's headline, findings and caveats.
Metrics:
  insight_recall     expected insights stated, over all expected insights
  untraceable_rate   answers with a number that is neither in the result rows nor a simple calculation on them (total,
                     share, % change, ratio, mean, median, cumulative top-k share) nor a gold value nor a number the
                     answer's computed insights carry (code-computed from a second query: a total without the LIMIT,
                     days covered by a period): an invented number
  derived_per_answer numbers that are calculations on the rows (shares, changes, ratios): interpretation, not repetition
  causal_claims      answers that state a cause ("because", "due to", "driven by") without saying the data can't prove it
Writes evals/insight_results_<label>.json/.md (or analysis_results_<label> for --file analyses.jsonl).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg

from run_chat_eval import CAUSAL_ACK, DONE, call, pct

HERE = Path(__file__).resolve().parent
NUM = re.compile(r"(?<![\w.])[£$€]?\s?(-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?)\s?(k|m|bn|million|billion|thousand)?\b", re.I)
MULT = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "bn": 1e9, "billion": 1e9}
CAUSE = re.compile(r"\b(because|due to|driven by|caused by|as a result of|thanks to|owing to)\b", re.I)
SMALL = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 20, 25, 50, 100}


def numbers(text: str) -> list[float]:
    out = []
    for m in NUM.finditer(text):
        try:
            v = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        out.append(v * MULT.get((m.group(2) or "").lower(), 1))
    return out


def text_of(r: dict[str, Any]) -> str:
    parts = [r.get("summary") or "", *(r.get("key_findings") or [])]
    parts += [i.get("text", "") for i in (r.get("insights") or [])]
    rep = r.get("report") or {}
    parts += [rep.get("headline") or "", *[f.get("text", "") for f in rep.get("findings") or []], *(rep.get("caveats") or [])]
    if r.get("status") != "completed" and r.get("error"):
        parts.append(r["error"])
    return "\n".join(p for p in parts if p)


def tables_of(r: dict[str, Any]) -> list[tuple[list[str], list[list[Any]]]]:
    out = [(r.get("columns") or [], r.get("rows") or [])]
    out += [(s.get("columns") or [], s.get("rows") or []) for s in r.get("sections") or []]
    return [t for t in out if t[1]]


def _f(v: Any) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v)
        except ValueError:
            return None
    return None


def direct_and_derived(tables) -> tuple[set[float], set[float]]:
    """Numbers shown in the rows, and simple calculations on them (what a careful analyst could state from the result)."""
    direct: set[float] = set()
    derived: set[float] = set()
    for cols, rows in tables:
        for r in rows:
            for v in r:
                if isinstance(v, str):
                    direct.update(numbers(v))
                elif (x := _f(v)) is not None:
                    direct.add(x)
        derived.add(float(len(rows)))
        width = len(rows[0])
        numeric = [i for i in range(width) if all(_f(r[i]) is not None for r in rows if r[i] is not None)
                   and any(_f(r[i]) is not None for r in rows)]
        series = {i: [_f(r[i]) for r in rows if _f(r[i]) is not None] for i in numeric}
        for i, vals in series.items():
            tot = sum(vals)
            derived.update({tot, statistics.mean(vals), statistics.median(vals)})
            if tot:
                derived.update(100 * v / tot for v in vals)
                srt = sorted(vals, reverse=True)
                derived.update(100 * sum(srt[:k]) / tot for k in range(1, min(len(srt), 10) + 1))
            derived.update(100 * (b - a) / a for a, b in zip(vals, vals[1:]) if a)     # period-to-period changes, any length
            few = vals[:40]
            for a in few:
                for b in few:
                    if a and a != b:
                        derived.update({100 * (b - a) / a, b - a, b / a})
            for j, other in series.items():
                if j != i and sum(other):
                    derived.add(tot / sum(other))
                    derived.update(_f(r[i]) / _f(r[j]) for r in rows if _f(r[i]) is not None and _f(r[j]))
    return direct, derived - direct


def near(n: float, pool: set[float]) -> bool:
    return any(abs(n - a) <= max(0.6, abs(a) * 0.01) or round(a) == n or round(a, 1) == n for a in pool)


def hit(e: dict[str, Any], text: str, golds: list[float]) -> bool:
    if "pattern" in e:
        return bool(re.search(e["pattern"], text, re.I))
    ns = numbers(text)
    if e["unit"] == "pct":
        return any(abs(n - g) <= 0.6 or round(g) == n for g in golds for n in ns)
    return any(abs(n - g) <= max(1.0, abs(g) * 0.01) for g in golds for n in ns)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:8102/api/v1")
    ap.add_argument("--key", default="dev-only-change-me")
    ap.add_argument("--db", default=os.getenv("EVAL_DB", "postgresql://analyst_ro:analyst-ro-dev@127.0.0.1:5433/analyst"))
    ap.add_argument("--file", default="insights.jsonl")
    ap.add_argument("--label", default="after")
    ap.add_argument("--mode", choices=["question", "analysis"], default=None, help="send the question in this mode (analysis = deep analysis)")
    ap.add_argument("--only")
    ap.add_argument("--check-gold", action="store_true")
    a = ap.parse_args()
    cases = [json.loads(x) for x in (HERE / a.file).read_text(encoding="utf-8").splitlines() if x.strip()]
    if a.only:
        cases = [c for c in cases if c["id"] in a.only.split(",")]
    with psycopg.connect(a.db, autocommit=True) as db:
        golds = {(c["id"], k): [float(db.execute(g).fetchone()[0]) for g in e["gold"]]
                 for c in cases for k, e in enumerate(c["expect"]) if "gold" in e}
    if a.check_gold:
        for (cid, k), v in golds.items():
            print(cid, k, [round(x, 2) for x in v])
        return
    rows = []
    for c in cases:
        t0 = time.perf_counter()
        body: dict[str, Any] = {"question": c["q"], "dataset": c["dataset"]}
        if a.mode:
            body["mode"] = a.mode
        aid = call(a.api, a.key, "/analytics/questions", body)["id"]
        while True:
            r = call(a.api, a.key, f"/analytics/questions/{aid}")
            if r["status"] in DONE or time.perf_counter() - t0 > 600:
                break
            time.sleep(1)
        text = text_of(r)
        all_golds = {g for (cid, _), v in golds.items() if cid == c["id"] for g in v}
        hits = [hit(e, text, golds.get((c["id"], k), [])) for k, e in enumerate(c["expect"])]
        direct, derived = direct_and_derived(tables_of(r))
        # numbers the insight engine computed (totals behind a top-N list, days covered by an incomplete period): computed
        # by code from data the eval doesn't see, so traceable, but counted separately
        coded = {float(n) for i in [*(r.get("insights") or []), *(x for s in r.get("sections") or [] for x in s.get("insights") or [])]
                 for n in i.get("numbers", []) if isinstance(n, (int, float))}
        said = [n for n in numbers(text) if not (float(n).is_integer() and n in SMALL)]
        untraceable = [n for n in said if not near(n, direct | derived | all_golds | coded) and not (1900 <= n <= 2100)]
        n_derived = len([n for n in said if not near(n, direct) and near(n, derived | all_golds)])
        causal = bool(CAUSE.search(text)) and not CAUSAL_ACK.search(text)
        row = {"id": c["id"], "dataset": c["dataset"], "q": c["q"], "status": r["status"], "hits": hits,
               "expect": [e["desc"] for e in c["expect"]], "untraceable": untraceable, "derived": n_derived, "causal": causal,
               "sections": len(r.get("sections") or []), "latency_s": round(time.perf_counter() - t0, 1), "text": text[:1500]}
        rows.append(row)
        print(f"{c['id']:<4} {r['status']:<19} {sum(hits)}/{len(hits)} derived={n_derived} untraceable={untraceable[:4]} "
              f"{'CAUSAL ' if causal else ''}{row['latency_s']}s", flush=True)
    n_exp = sum(len(r["hits"]) for r in rows)
    m = {"cases": len(rows), "completed": sum(r["status"] == "completed" for r in rows),
         "insight_recall": pct(sum(sum(r["hits"]) for r in rows), n_exp),
         "cases_all_insights": pct(sum(all(r["hits"]) for r in rows), len(rows)),
         "untraceable_rate": pct(sum(bool(r["untraceable"]) for r in rows), len(rows)),
         "derived_per_answer": round(sum(r["derived"] for r in rows) / len(rows), 2) if rows else None,
         "causal_claims": pct(sum(r["causal"] for r in rows), len(rows)),
         "median_latency_s": statistics.median(r["latency_s"] for r in rows) if rows else None}
    stem = "analysis_results" if "analyses" in a.file else "insight_results"
    meta = {"date": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"), "label": a.label, "file": a.file, "mode": a.mode,
            "hardware": "Windows host, Ollama in Docker (RTX 3050 4 GB)"}
    (HERE / f"{stem}_{a.label}.json").write_text(json.dumps({"meta": meta, "metrics": m, "rows": rows}, indent=1, default=str), encoding="utf-8")
    md = [f"# {'Analysis' if stem.startswith('analysis') else 'Insight'} evaluation ({a.label})", "",
          f"{meta['date']} · {meta['hardware']} · {a.file}{' · mode ' + a.mode if a.mode else ''}", "",
          "| Metric | Value |", "|---|---|", *[f"| {k.replace('_', ' ')} | {v} |" for k, v in m.items()], "",
          "| Case | Question | Status | Expected insights (✓ stated) | Derived | Untraceable | Latency |", "|---|---|---|---|---|---|---|"]
    md += [f"| {r['id']} | {r['q']} | {r['status']} | {'; '.join(('✓ ' if h else '✗ ') + d for h, d in zip(r['hits'], r['expect']))} | "
           f"{r['derived']} | {', '.join(f'{x:g}' for x in r['untraceable'][:5]) or '–'} | {r['latency_s']} s |" for r in rows]
    md += ["", "## Answers", ""] + [f"**{r['id']}** {r['q']}\n\n> {r['text'].replace(chr(10), chr(10) + '> ')}\n" for r in rows]
    (HERE / f"{stem}_{a.label}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(m, indent=1))


if __name__ == "__main__":
    main()
