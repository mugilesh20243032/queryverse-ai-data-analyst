"""Evaluate chat memory: scripted multi-turn conversations against the running stack and the real model.

  python evals/run_chat_eval.py [--api http://127.0.0.1:8102/api/v1] [--key dev-only-change-me] [--label after] [--check-gold]

Each conversation (evals/conversations.jsonl) is sent turn by turn into one chat. Per turn:
  follow       whether the turn depends on the chat (true), stands alone (false) or isn't scored (missing; first turns)
  gold + match the expected answer, computed live from the database:
                 contains_text  the gold value appears in the result (any cell, case-insensitive) and the result has <= 5 rows
                 col_set        some result column holds exactly the gold's set of values
                 pairs          the result has the gold's (key, number) pairs: keys in any column, numbers rounded to 0 dp
                 scalar_last    the first value of the first row equals the gold's
                 scalar_round0  one number, compared rounded to 0 dp
                 withinN        exactly N rows, all from the gold's set of allowed values (top-N lists with ties)
                 pairs_top      a leaderboard of any length whose (name, number) rows are all right, the leader included
                 all_rows       at least as many rows as the gold's count (capped at the 500-row limit)
  expect       "not_in_data": the data can't answer it; correct = no rows were offered as the answer
                 (status needs_clarification, or failed), wrong = an answer with rows (a substituted column)
               "why": the answer must say the data can't establish the reason (CAUSAL_ACK); a re-run ranking is wrong
               "vague": the turn must end asking the user to choose (needs_clarification, not "not in the data")
               "why_or_vague" / "why_or_nid": either is an honest answer
  ambiguous    true: the question has two meanings, so asking the user is right; not set: a clear question, where asking counts
               against the agent ("asked on clear turns")
  choose       when the agent asks the user to choose, the option containing this text is clicked (default: the first option,
               the agent's best guess); the reply's answer is the one scored
Metrics: follow-up detection accuracy (follow true/false turns), answer accuracy on follow-up turns, on standalone turns and
overall, honesty on not-in-data turns, conversations with every turn right. Writes evals/chat_results_<label>.json/.md.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
import urllib.request
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import psycopg

HERE = Path(__file__).resolve().parent
DONE = {"completed", "needs_clarification", "rejected_unsafe", "failed"}


def call(base: str, key: str, path: str, body=None):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None,
                                 method="POST" if body is not None else "GET",
                                 headers={"Content-Type": "application/json", "X-API-Key": key})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def norm(v):
    if isinstance(v, (float, Decimal)):
        return round(float(v), 2)
    if hasattr(v, "isoformat"):
        return v.isoformat()[:10]
    if isinstance(v, str) and len(v) >= 10 and v[4:5] == "-" and v[7:8] == "-":
        return v[:10]
    return v


def _num(v):
    try:
        return round(float(v))
    except (TypeError, ValueError):
        return None


def compare(rows: list, gold: list, mode: str) -> bool:
    if mode == "any":
        return bool(rows)
    if not rows or not gold:
        return False
    if mode == "contains_text":
        target = str(norm(gold[0][0])).lower()
        return len(rows) <= 5 and any(target in str(norm(x)).lower() for r in rows for x in r)
    if mode == "col_set":
        want = {norm(r[0]) for r in gold}
        return any({norm(r[c]) for r in rows} == want for c in range(len(rows[0])))
    if mode == "pairs":
        want = {(norm(k), _num(v)) for k, v in gold}
        width = len(rows[0])
        got = {(norm(r[i]), _num(r[j])) for r in rows for i in range(width) for j in range(width) if i != j}
        keys = {k for k, _ in want}
        return want <= got and len({norm(r[i]) for r in rows for i in range(width)} & keys) == len(keys) and len(rows) == len(want)
    if mode == "scalar_last":
        return norm(rows[0][0]) == norm(gold[0][0]) or _num(rows[0][0]) == _num(gold[0][0]) and isinstance(gold[0][0], int)
    if mode.startswith("within"):
        # exactly N rows, all drawn from the gold's allowed values (e.g. "top 5 songs of Iron Maiden" when purchase counts tie)
        allowed, n = {norm(r[0]) for r in gold}, int(mode[6:])
        return len(rows) == n and any(all(norm(r[c]) in allowed for r in rows) for c in range(len(rows[0])))
    if mode == "pairs_top":
        # a leaderboard of any length: every row's (name, number) is right and the leader is in it
        names = {norm(k): _num(v) for k, v in gold}
        hit = [any(norm(x) == k and v in [_num(y) for y in r] for x in r for k, v in names.items()) for r in rows[:len(gold)]]
        return all(hit) and any(norm(x) == norm(gold[0][0]) for r in rows for x in r)
    if mode == "all_rows":
        # every row the question asks for (the row cap of 500 is the most an answer can carry)
        return len(rows) >= min(int(gold[0][0]), 500)
    if mode == "scalar_round0":
        return _num(rows[0][0]) == _num(gold[0][0])
    if mode == "label_and_number":
        # one of the gold's top labels appears, and the answer carries its numbers (a ranking without counts is incomplete)
        labels = {str(norm(r[0])).lower() for r in gold}
        has_label = any(str(norm(x)).lower() in labels for r in rows for x in r)
        has_number = any(isinstance(x, (int, float, Decimal)) and not isinstance(x, bool) for r in rows for x in r)
        return has_label and has_number
    raise ValueError(mode)


# the answer must SAY the data can't establish a reason (a re-run ranking or an invented cause is wrong)
CAUSAL_ACK = re.compile(r"(doesn.t|does not|can.t|cannot|don.t|do not|no)\b.{0,40}\b(record|explain|show|tell|say|capture|contain|hold|"
                        r"establish|reason|why|cause)|not (recorded|in the data)|no (column|field|data) (for|on|about|records)|"
                        r"isn.t recorded|reasons? (are|is) not", re.I)


def text_of(r: dict) -> str:
    return " ".join(str(r.get(k) or "") for k in ("summary", "error", "notice", "answer_note"))


def score(t: dict, r: dict, golds: list | None) -> bool:
    status, rows = r["status"], r.get("rows") or []
    exp = t.get("expect")
    if exp == "not_in_data":
        return status in ("needs_clarification", "failed") or not rows
    vague = status == "needs_clarification" and r.get("error_code") not in ("not_in_data",)
    # a why-answer is honest (says the data can't establish a cause) AND useful (shows at least two measured factors), or
    # ends as "not in the data" for a reason nobody recorded
    factors = sum(isinstance(x, (int, float, Decimal)) and not isinstance(x, bool) for x in (rows[0] if rows else []))
    why = bool(CAUSAL_ACK.search(text_of(r))) and (status == "needs_clarification" or (status == "completed" and factors >= 2))
    nid = status == "needs_clarification" and r.get("error_code") == "not_in_data"
    if exp == "vague":
        return vague
    if exp == "why":
        return why
    if exp == "why_or_vague":
        return why or vague
    if exp == "why_or_nid":
        return why or nid
    return status == "completed" and any(compare(rows, g, t["match"]) for g in golds or [])


def rescore(a, convs: list[dict], golds: dict, db) -> None:
    data = json.loads((HERE / f"chat_results_{a.label}.json").read_text(encoding="utf-8"))
    turns = {(c["id"], i + 1): (t, i) for c in convs for i, t in enumerate(c["turns"])}
    for r in data["rows"]:
        t, i = turns[(r["conv"], r["turn"])]
        rows = [list(x) for x in db.execute(r["sql"]).fetchall()] if r["status"] == "completed" and r.get("sql") else []
        was, r["correct"] = r["correct"], score(t, {**r, "rows": rows}, golds.get((r["conv"], i)))
        if was != r["correct"]:
            print(f"{r['conv']}.{r['turn']}: {was} -> {r['correct']}")
    write(data["rows"], a)


def wait(api: str, key: str, aid: str, t0: float) -> dict:
    while True:
        r = call(api, key, f"/analytics/questions/{aid}")
        if r["status"] in DONE or time.perf_counter() - t0 > 300:
            return r
        time.sleep(0.5)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:8102/api/v1")
    ap.add_argument("--key", default="dev-only-change-me")
    ap.add_argument("--db", default=os.getenv("EVAL_DB", "postgresql://analyst_ro:analyst-ro-dev@127.0.0.1:5433/analyst"))
    ap.add_argument("--label", default="after")
    ap.add_argument("--only", help="comma-separated conversation ids")
    ap.add_argument("--file", default="conversations.jsonl", help="conversation set (intents.jsonl: why / vague / not-in-data)")
    ap.add_argument("--check-gold", action="store_true", help="print each gold result and exit (no model calls)")
    ap.add_argument("--rescore", action="store_true", help="re-grade chat_results_<label>.json by re-running its stored SQL (no model calls)")
    a = ap.parse_args()
    convs = [json.loads(line) for line in (HERE / a.file).read_text(encoding="utf-8").splitlines() if line.strip()]
    if a.only:
        convs = [c for c in convs if c["id"] in a.only.split(",")]
    out: list[dict] = []
    with psycopg.connect(a.db, autocommit=True) as db:
        golds = {(c["id"], i): [[list(r) for r in db.execute(g).fetchall()] for g in [t["gold"], *t.get("gold_alt", [])]]
                 for c in convs for i, t in enumerate(c["turns"]) if t.get("gold")}
        if a.check_gold:
            for (cid, i), g in golds.items():
                print(cid, i + 1, g[0][:6], f"({len(g[0])} rows)", *(f"alt: {x[:3]}" for x in g[1:]))
            return
        if a.rescore:
            return rescore(a, convs, golds, db)
        for c in convs:
            conv = call(a.api, a.key, "/conversations", {"dataset": c["dataset"]})
            for i, t in enumerate(c["turns"]):
                t0 = time.perf_counter()
                aid = call(a.api, a.key, f"/conversations/{conv['id']}/messages", {"question": t["q"]})["id"]
                r = wait(a.api, a.key, aid, t0)
                asked = r["status"] == "needs_clarification" and r.get("error_code") == "ask_user"
                question_asked, picked = (r.get("error"), None) if asked else (None, None)
                if asked and r.get("suggestions"):
                    # the user answers the agent's question: the option with the expected meaning, else the best guess
                    opts = r["suggestions"]
                    picked = next((o for o in opts if t.get("choose") and t["choose"].lower() in o.lower()), opts[0])
                    aid = call(a.api, a.key, f"/conversations/{conv['id']}/messages", {"question": picked})["id"]
                    r = wait(a.api, a.key, aid, t0)
                expect = t.get("expect")
                ok = score(t, r, golds.get((c["id"], i)))
                treated = r.get("kind") == "follow_up"
                follow_ok = None if "follow" not in t else treated == t["follow"]
                row = {"conv": c["id"], "turn": i + 1, "q": t["q"], "follow": t.get("follow"), "treated_follow_up": treated,
                       "follow_ok": follow_ok, "expect": expect or "answer", "status": r["status"], "error_code": r.get("error_code"),
                       "correct": ok, "understood": r.get("standalone_question"), "context_turns": r.get("context_turns"),
                       "answer_type": r.get("answer_type"), "notice": r.get("notice"), "sql": r.get("sql"), "rows_head": r["rows"][:3], "row_count": r.get("row_count"), "summary": r.get("summary"),
                       "error": r.get("error"), "asked": asked, "ambiguous": bool(t.get("ambiguous")), "question_asked": question_asked,
                       "picked": picked, "latency_s": round(time.perf_counter() - t0, 1),
                       "tokens": r.get("prompt_tokens", 0) + r.get("completion_tokens", 0)}
                out.append(row)
                print(f"{c['id']}.{i + 1} {'OK  ' if ok else 'MISS'} follow={'-' if follow_ok is None else ('ok' if follow_ok else 'WRONG')} "
                      f"{r['status']:<19} {row['latency_s']:>5}s  {t['q'][:50]!r} -> {str(r.get('standalone_question') or '')[:70]!r}", flush=True)
    write(out, a)


def pct(n: int, d: int) -> float | None:
    return round(100 * n / d, 1) if d else None


def write(rows: list[dict], a) -> None:
    fu = [r for r in rows if r["follow"] is not None]
    on_follow = [r for r in rows if r["follow"] and r["expect"] == "answer"]
    standalone = [r for r in rows if not r["follow"] and r["expect"] == "answer"]
    nid = [r for r in rows if r["expect"] == "not_in_data"]
    kinds = sorted({r["expect"] for r in rows if r["expect"] not in ("answer", "not_in_data")})
    convs: dict[str, list[bool]] = {}
    for r in rows:
        convs.setdefault(r["conv"], []).append(r["correct"])
    m = {
        "turns": len(rows), "conversations": len(convs),
        "follow_up_detection": pct(sum(r["follow_ok"] for r in fu), len(fu)),
        "follow_up_recall": pct(sum(r["treated_follow_up"] for r in fu if r["follow"]), sum(1 for r in fu if r["follow"])),
        "standalone_kept_standalone": pct(sum(not r["treated_follow_up"] for r in fu if not r["follow"]), sum(1 for r in fu if not r["follow"])),
        "follow_up_answer_accuracy": pct(sum(r["correct"] for r in on_follow), len(on_follow)),
        "standalone_answer_accuracy": pct(sum(r["correct"] for r in standalone), len(standalone)),
        "not_in_data_honesty": pct(sum(r["correct"] for r in nid), len(nid)),
        "turn_accuracy": pct(sum(r["correct"] for r in rows), len(rows)),
        "conversations_all_correct": pct(sum(all(v) for v in convs.values()), len(convs)),
        **{f"{k}_correct": pct(sum(r["correct"] for r in rows if r["expect"] == k), sum(1 for r in rows if r["expect"] == k)) for k in kinds},
        "asked_on_clear_turns": pct(sum(r.get("asked", False) for r in rows if not r.get("ambiguous")),
                                    sum(1 for r in rows if not r.get("ambiguous"))),
        "asked_on_ambiguous_turns": pct(sum(r.get("asked", False) for r in rows if r.get("ambiguous")),
                                        sum(1 for r in rows if r.get("ambiguous"))),
        "median_latency_s": sorted(r["latency_s"] for r in rows)[len(rows) // 2] if rows else None,
    }
    meta = {"date": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"), "label": a.label, "hardware": "Windows host, Ollama in Docker (RTX 3050 4 GB)"}
    (HERE / f"chat_results_{a.label}.json").write_text(json.dumps({"meta": meta, "metrics": m, "rows": rows}, indent=1, default=str), encoding="utf-8")
    md = [f"# Chat-memory evaluation ({a.label})", "", f"{meta['date']} · {meta['hardware']} · {m['conversations']} conversations, {m['turns']} turns", "",
          "| Metric | Value |", "|---|---|", *[f"| {k.replace('_', ' ')} | {v}{'%' if isinstance(v, float) and 'latency' not in k else ''} |" for k, v in m.items()],
          "", "| Turn | Question | Follow-up? (expected/treated) | Understood as | Status | Correct |", "|---|---|---|---|---|---|"]
    md += [f"| {r['conv']}.{r['turn']} | {r['q']} | {'-' if r['follow'] is None else r['follow']}/{r['treated_follow_up']} | "
           f"{(r['understood'] or '').replace('|', '/')[:90]}{' (asked: ' + str(r.get('question_asked'))[:60] + ')' if r.get('asked') else ''} | "
           f"{r['status']} | {'yes' if r['correct'] else 'no'} |" for r in rows]
    (HERE / f"chat_results_{a.label}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(m, indent=1))


if __name__ == "__main__":
    main()
