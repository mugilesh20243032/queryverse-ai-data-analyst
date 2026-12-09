"""Evaluate chart choice: does the default chart fit what the question asks for, given the data that came back?

  python evals/run_chart_eval.py [--label after] [--only V1,V2]

Each case (evals/charts.jsonl) has the question's intent (trend, share, ranking, distribution, relationship, geography, two
measures, ...) and the charts that would be right for it ("ok"). Every question runs through the real stack and model.
Metrics, over the questions that completed:
  default_fits   the chart shown first is one of the right ones
  right_offered  a right chart is among the options the user can switch to
  options        how many chart types were offered on average
Writes evals/chart_results_<label>.json/.md. The judgement of "right" is the author's; it is listed per case for review.
"""
from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from run_chat_eval import call, pct

HERE = Path(__file__).resolve().parent
DONE = {"completed", "needs_clarification", "rejected_unsafe", "failed"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:8102/api/v1")
    ap.add_argument("--key", default="dev-only-change-me")
    ap.add_argument("--label", default="after")
    ap.add_argument("--only")
    a = ap.parse_args()
    cases = [json.loads(x) for x in (HERE / "charts.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    if a.only:
        cases = [c for c in cases if c["id"] in a.only.split(",")]
    rows = []
    for c in cases:
        t0 = time.perf_counter()
        aid = call(a.api, a.key, "/analytics/questions", {"question": c["q"], "dataset": c["dataset"]})["id"]
        while True:
            r = call(a.api, a.key, f"/analytics/questions/{aid}")
            if r["status"] in DONE or time.perf_counter() - t0 > 300:
                break
            time.sleep(0.5)
        ch = r.get("chart") or {}
        alts = ch.get("alternatives") or []
        row = {"id": c["id"], "dataset": c["dataset"], "q": c["q"], "intent": c["intent"], "ok": c["ok"], "status": r["status"],
               "chart": ch.get("type"), "alternatives": alts, "chart_reason": ch.get("reason"), "columns": r.get("columns"),
               "row_count": r.get("row_count"), "default_fits": ch.get("type") in c["ok"],
               "right_offered": any(x in c["ok"] for x in alts), "latency_s": round(time.perf_counter() - t0, 1)}
        rows.append(row)
        print(f"{c['id']:<4} {r['status']:<19} {str(ch.get('type')):<12} {'FIT ' if row['default_fits'] else 'MISS'} "
              f"want {'/'.join(c['ok']):<28} cols={r.get('columns')} n={r.get('row_count')}", flush=True)
    done = [r for r in rows if r["status"] == "completed"]
    by: dict[str, list[bool]] = defaultdict(list)
    for r in done:
        by[r["intent"]].append(r["default_fits"])
    m = {"cases": len(rows), "completed": len(done),
         "default_fits": pct(sum(r["default_fits"] for r in done), len(done)),
         "right_offered": pct(sum(r["right_offered"] for r in done), len(done)),
         "options_mean": round(sum(len(r["alternatives"]) for r in done) / len(done), 1) if done else None,
         "chart_types_used": sorted({r["chart"] for r in done if r["chart"]}),
         "by_intent": {k: f"{sum(v)}/{len(v)}" for k, v in sorted(by.items())}}
    meta = {"date": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"), "label": a.label, "hardware": "Windows host, Ollama in Docker (RTX 3050 4 GB)"}
    (HERE / f"chart_results_{a.label}.json").write_text(json.dumps({"meta": meta, "metrics": m, "rows": rows}, indent=1, default=str), encoding="utf-8")
    md = [f"# Chart evaluation ({a.label})", "", f"{meta['date']} · {meta['hardware']} · {m['cases']} questions", "",
          "| Metric | Value |", "|---|---|", *[f"| {k.replace('_', ' ')} | {v} |" for k, v in m.items()], "",
          "| Case | Question | Intent | Right charts | Shown | Offered | Fits |", "|---|---|---|---|---|---|---|"]
    md += [f"| {r['id']} | {r['q']} | {r['intent']} | {', '.join(r['ok'])} | {r['chart']} | {', '.join(r['alternatives'])} | "
           f"{'yes' if r['default_fits'] else 'no'}{'' if r['status'] == 'completed' else ' (' + r['status'] + ')'} |" for r in rows]
    (HERE / f"chart_results_{a.label}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(m, indent=1))


if __name__ == "__main__":
    main()
