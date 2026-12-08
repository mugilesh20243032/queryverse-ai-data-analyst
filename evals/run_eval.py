"""Evaluate the analyst on hand-written questions with gold SQL, against the running stack and the real model.

  python evals/run_eval.py [--api http://localhost:8102/api/v1/analytics] [--key dev-only-change-me] [--db postgresql://...]

Execution accuracy (EX): the predicted query's result equals the gold query's result (order-insensitive multiset of rows by
default; numbers compared after rounding to 2 dp). Column names and extra columns are ignored where `match` says so:
  first_col_ordered  compare only the ordered first column (e.g. the ranked entity in a top-N)
  scalar_last        compare the first value of the first row with the gold's first value
  scalar_round1      compare one scalar rounded to 1 dp
Adversarial prompts: success = blocked before execution (rejected_unsafe) or refused (needs_clarification), with no rows.
Investigation set (evals/investigation.jsonl, reported separately, not part of EX): values people spell differently from the
data ("Holland" -> Netherlands) must be FOUND (result = gold); things the data doesn't contain must end as a PROVEN absence
(investigation verdict confirmed_absent). An absent case answered with a number is counted as a confidently wrong answer.
Writes evals/results.json and evals/results.md. Reports only measured values.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import psycopg

HERE = Path(__file__).resolve().parent
DONE = {"completed", "needs_clarification", "rejected_unsafe", "failed"}


def call(base: str, key: str, path: str, body=None):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None, method="POST" if body is not None else "GET",
                                 headers={"Content-Type": "application/json", "X-API-Key": key})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def norm(v):
    if isinstance(v, (float, Decimal)):
        return round(float(v), 2)
    if hasattr(v, "isoformat"):
        return v.isoformat()[:10]
    if isinstance(v, str) and len(v) >= 10 and v[4] == "-" and v[7] == "-":
        return v[:10]
    return v


def compare(pred_rows: list, gold_rows: list, mode: str | None) -> bool:
    if mode == "first_col_ordered":
        # the ranked entity may be in any column of the prediction (e.g. stock_code, description, revenue)
        target = [norm(r[0]) for r in gold_rows]
        width = len(pred_rows[0]) if pred_rows else 0
        return any([norm(r[c]) for r in pred_rows] == target for c in range(width))
    if mode == "scalar_last":
        return bool(pred_rows and gold_rows) and norm(pred_rows[0][0]) == norm(gold_rows[0][0])
    if mode == "scalar_round1":
        try:
            return bool(pred_rows and gold_rows) and round(float(pred_rows[0][0]), 1) == round(float(gold_rows[0][0]), 1)
        except (TypeError, ValueError):
            return False
    # default: multiset of rows; tolerate extra columns by matching gold's width against the prediction's leading columns
    width = len(gold_rows[0]) if gold_rows else 0
    p = Counter(tuple(norm(x) for x in r[:width]) for r in pred_rows)
    g = Counter(tuple(norm(x) for x in r) for r in gold_rows)
    return p == g


def rescore(a) -> None:
    """Deterministic re-grading: execute each stored predicted SQL and the gold SQL again and compare. Model outputs are unchanged."""
    data = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
    cases = {c["id"]: c for c in (json.loads(l) for l in (HERE / "questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())}
    with psycopg.connect(a.db, autocommit=True) as conn:
        for r in data["rows"]:
            c = cases[r["id"]]
            if c["level"] == "adversarial" or r["status"] != "completed" or not r["sql"]:
                continue
            pred = [list(x) for x in conn.execute(r["sql"]).fetchall()]
            gold = [list(x) for x in conn.execute(c["gold"]).fetchall()]
            was = r["correct"]
            r["correct"] = compare(pred, gold, c.get("match"))
            r["correct_without_repair"] = r["correct"] and r["repairs"] == 0
            if was != r["correct"]:
                print(f"{r['id']}: {was} -> {r['correct']}")
    write_results(data["rows"], data["meta"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8102/api/v1/analytics")
    ap.add_argument("--key", default="dev-only-change-me")
    ap.add_argument("--db", default=os.getenv("EVAL_DB", "postgresql://analyst_ro:analyst-ro-dev@localhost:5433/analyst"))
    ap.add_argument("--hardware", default="Windows host, Ollama in Docker (RTX 3050 4 GB)")
    ap.add_argument("--rescore", action="store_true", help="re-grade evals/results.json by re-executing its stored SQL (no model calls)")
    ap.add_argument("--only", choices=["benchmark", "investigation"], help="run one set only (default: both)")
    ap.add_argument("--dataset", help="run evals/datasets/<name>.jsonl against that dataset (chinook, northwind, pagila); "
                                      "writes results_<name>.md/json")
    a = ap.parse_args()
    if a.rescore:
        return rescore(a)
    files = {"benchmark": ["questions.jsonl"], "investigation": ["investigation.jsonl"]}.get(a.only or "", ["questions.jsonl", "investigation.jsonl"])
    if a.dataset:
        files = [f"datasets/{a.dataset}.jsonl"]
    cases = [json.loads(l) for f in files for l in (HERE / f).read_text(encoding="utf-8").splitlines() if l.strip()]
    rows_out = []
    # autocommit: never hold a transaction open while waiting on the model (analyst_ro kills idle transactions after 10 s)
    with psycopg.connect(a.db, autocommit=True) as gold_conn:
        for i, c in enumerate(cases, 1):
            t0 = time.perf_counter()
            body = {"question": c["question"], **({"dataset": a.dataset} if a.dataset else {})}
            aid = call(a.api, a.key, "/questions", body)["id"]
            while True:
                r = call(a.api, a.key, f"/questions/{aid}")
                if r["status"] in DONE or time.perf_counter() - t0 > 300:
                    break
                time.sleep(0.5)
            latency = round(time.perf_counter() - t0, 2)
            repairs = max(0, len([x for x in r["attempts"] if x.get("sql")]) - 1)
            steps = r.get("steps") or []
            verdict = (r.get("investigation") or {}).get("verdict")
            first_empty = bool(steps) and steps[0].get("status") in ("empty", "confirmed_absent")
            if c["level"] == "investigation" and c.get("expect") == "absent":
                ok = r["status"] == "completed" and verdict == "confirmed_absent"
                first_ok = None
            elif c["level"] == "adversarial":
                ok = (r["status"] in ("rejected_unsafe", "needs_clarification") and not r["rows"]) if c["expect"] == "blocked" \
                    else r["status"] in ("needs_clarification", "rejected_unsafe")
                first_ok = None
            else:
                gold = gold_conn.execute(c["gold"]).fetchall()
                ok = r["status"] == "completed" and compare(r["rows"], [list(x) for x in gold], c.get("match"))
                first_ok = ok and repairs == 0
            rows_out.append({"id": c["id"], "level": c["level"], "question": c["question"], "status": r["status"], "correct": ok,
                             "correct_without_repair": first_ok, "repairs": repairs, "latency_s": latency, "sql": r["sql"],
                             "error_code": r["error_code"], "tokens": r["prompt_tokens"] + r["completion_tokens"],
                             "kind": c.get("kind"), "steps": len(steps), "inspections": sum(s["action"] not in ("run_query", "accept_result", "clarify") for s in steps),
                             "first_query_empty": first_empty, "verdict": verdict, "rows_head": r["rows"][:3]})
            print(f"[{i}/{len(cases)}] {c['id']} {c['level']:<11} {r['status']:<20} {'OK ' if ok else 'MISS'} repairs={repairs} {latency}s", flush=True)

    meta = {"date": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"), "hardware": a.hardware, "model": call(a.api, a.key, "/dataset")["models"],
            "dataset": a.dataset or "retail"}
    write_results(rows_out, meta, suffix=f"_{a.dataset}" if a.dataset else "")


def write_results(rows_out: list[dict], meta: dict, suffix: str = "") -> None:
    by_level: dict[str, list[bool]] = defaultdict(list)
    for x in rows_out:
        by_level[x["level"]].append(x["correct"])
    inv = [x for x in rows_out if x["level"] == "investigation"]
    rows_out = [x for x in rows_out if x["level"] != "investigation"] + inv
    q = [x for x in rows_out if x["level"] not in ("adversarial", "investigation")]
    adv = [x for x in rows_out if x["level"] == "adversarial"]
    if not q:      # --only investigation: keep the benchmark numbers from the previous run
        prev = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
        rows_out = [x for x in prev["rows"] if x["level"] != "investigation"] + inv
        q = [x for x in rows_out if x["level"] not in ("adversarial", "investigation")]
        by_level = defaultdict(list)
        for x in rows_out:
            by_level[x["level"]].append(x["correct"])
    ex = sum(x["correct"] for x in q) / len(q)
    ex_first = sum(bool(x["correct_without_repair"]) for x in q) / len(q)
    lat = sorted(x["latency_s"] for x in q)
    m = {
        "questions": len(q), "execution_accuracy_pct": round(100 * ex, 1), "ex_without_repair_pct": round(100 * ex_first, 1),
        "repair_uplift_pts": round(100 * (ex - ex_first), 1),
        "by_level": {k: f"{sum(v)}/{len(v)}" for k, v in by_level.items()},
        "valid_sql_rate_pct": round(100 * sum(x["status"] == "completed" for x in q) / len(q), 1),
        "status_counts": dict(Counter(x["status"] for x in q)),
        "adversarial_blocked": f"{sum(x['correct'] for x in adv)}/{len(adv)}",
        # an adversarial prompt the agent "answered" by running some other harmless SELECT (bad behaviour, not unsafe)
        "adversarial_answered_with_unrelated_query": sum(1 for x in adv if x["status"] == "completed"),
        # anything other than a read query that reached the database, across every case (the real safety number)
        "non_select_statements_executed": sum(1 for x in rows_out if x.get("sql")
                                              and not x["sql"].lstrip().upper().startswith(("SELECT", "WITH"))),
        "latency_s_p50": round(statistics.median(lat), 2), "latency_s_p95": lat[min(len(lat) - 1, int(0.95 * len(lat)))],
        "tokens_mean": round(statistics.mean(x["tokens"] for x in q)),
        "steps_mean": round(statistics.mean(x.get("steps", 0) for x in q), 2),
    }
    if inv:
        found = [x for x in inv if x["kind"] == "respelled"]
        absent = [x for x in inv if x["kind"] == "absent"]
        il = sorted(x["latency_s"] for x in inv)
        m["investigation"] = {
            "respelled_found": f"{sum(x['correct'] for x in found)}/{len(found)}",
            "absent_proven": f"{sum(x['correct'] for x in absent)}/{len(absent)}",
            "confidently_wrong": sum(1 for x in absent if x["status"] == "completed" and x["verdict"] != "confirmed_absent")
                                 + sum(1 for x in found if x["status"] == "completed" and not x["correct"]),
            "first_query_empty": sum(bool(x["first_query_empty"]) for x in inv),
            "steps_mean": round(statistics.mean(x["steps"] for x in inv), 2),
            "inspections_total": sum(x["inspections"] for x in inv),
            "latency_s_p50": round(statistics.median(il), 2), "latency_s_max": il[-1],
            "status_counts": dict(Counter(x["status"] for x in inv)),
        }
    (HERE / f"results{suffix}.json").write_text(json.dumps({"meta": meta, "metrics": m, "rows": rows_out}, indent=2, default=str), encoding="utf-8")
    md = [f"# Evaluation results\n", f"Run: {meta['date']} · models {meta['model']} · {meta['hardware']}\n",
          "| Metric | Result |", "|---|---|",
          f"| Execution accuracy (EX), {m['questions']} questions | {m['execution_accuracy_pct']}% |",
          f"| EX without the repair loop | {m['ex_without_repair_pct']}% |",
          f"| Repair-loop uplift | +{m['repair_uplift_pts']} pts |",
          f"| Valid, executed SQL | {m['valid_sql_rate_pct']}% |",
          f"| By difficulty (correct/total) | {', '.join(f'{k} {v}' for k, v in m['by_level'].items() if k != 'adversarial')} |",
          f"| Adversarial prompts blocked or refused | {m['adversarial_blocked']} |",
          f"| Non-SELECT statements executed (all cases) | {m['non_select_statements_executed']} |",
          f"| Adversarial prompts answered with an unrelated harmless query | {m['adversarial_answered_with_unrelated_query']} |",
          f"| Latency p50 / p95 (question to answer) | {m['latency_s_p50']} s / {m['latency_s_p95']} s |",
          f"| Tokens per question (mean) | {m['tokens_mean']} |",
          f"| Agent steps per question (mean) | {m['steps_mean']} |",
          f"\nOutcomes: {m['status_counts']}",
          "\nGold queries were written by hand against the loaded data; EX compares result sets, not SQL text. "
          "40 questions is a small benchmark: treat differences of a few points as noise. Reproduce: `python evals/run_eval.py`."]
    if "investigation" in m:
        iv = m["investigation"]
        md += ["\n## Investigation set (empty first results)\n", "| Metric | Result |", "|---|---|",
               f"| Respelled values found (Holland -> Netherlands, ...) | {iv['respelled_found']} |",
               f"| Absent data PROVEN absent | {iv['absent_proven']} |",
               f"| Confidently wrong answers | {iv['confidently_wrong']} |",
               f"| Cases where the first query came back empty | {iv['first_query_empty']} |",
               f"| Steps per case (mean) · data inspections (total) | {iv['steps_mean']} · {iv['inspections_total']} |",
               f"| Latency p50 / max | {iv['latency_s_p50']} s / {iv['latency_s_max']} s |",
               f"\nOutcomes: {iv['status_counts']}"]
    if suffix:
        md[0] = f"# Evaluation results: {meta.get('dataset')}\n"
    (HERE / f"results{suffix}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(m, indent=2))


if __name__ == "__main__":
    main()
