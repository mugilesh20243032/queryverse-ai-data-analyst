"""Deep analysis: an open question ("analyse our customers", "why did revenue drop in December?") answered from several
angles, each one a normal agent run (validator, read-only execution, result checks, computed insights), then one report.

The model proposes the angles and writes the report; code decides everything that has to be right:
  - angles are checked (deduplicated, capped at 5, unsafe ones dropped); if the model's plan is unusable, the angles come
    from the dataset's example questions that share the most words with the question
  - every finding must cite an angle, and its numbers must be in that angle's rows or computed insights; findings that
    fail are dropped (not the whole report), and missing findings are filled with the angles' top computed insights
  - the headline is checked against all angles; if it fails, it is built from the top insights
  - caveats from the insights (incomplete periods, unidentified customers) are always included
"""
from __future__ import annotations

import re
from typing import Any

from ..services.intent import unsafe_request
from ..services.summary_guard import compute_facts, summary_is_grounded

MAX_ANGLES = 5
# open, multi-part questions: worth several queries. Narrow on purpose: a plain question stays on the fast single-query path.
ANALYSIS = re.compile(r"\b(analy[sz]e|analysis|deep[- ]dive|overview of|give me (an )?overview|what drives|drivers? of|"
                      r"insights? (into|on|about)|tell me about our|how (is|are) (our|the) \w+( \w+)? (doing|performing))\b", re.I)
WORD = re.compile(r"[a-z]{3,}")
STOP = {"the", "and", "for", "our", "what", "which", "how", "are", "was", "were", "with", "from", "into", "about", "give", "deep",
        "dive", "analyse", "analyze", "analysis", "overview", "tell", "per", "each", "most", "top", "show", "list"}


def wants_analysis(question: str) -> bool:
    return bool(ANALYSIS.search(question))


def _words(s: str) -> set[str]:
    return {w for w in WORD.findall(s.lower()) if w not in STOP}


def fallback_angles(question: str, examples: list[str]) -> list[dict[str, str]]:
    """The dataset's example questions closest to the question (they are known to be answerable)."""
    q = _words(question)
    ranked = sorted(examples, key=lambda e: -len(q & _words(e)))
    picked = [e for e in ranked if q & _words(e)][:4] or ranked[:4]
    return [{"question": e, "purpose": "related example question"} for e in picked] or [{"question": question, "purpose": "the question itself"}]


def choose_angles(planned: list[dict[str, str]], question: str, examples: list[str]) -> tuple[list[dict[str, str]], bool]:
    """(angles, planned_by_model). Deduplicated, at most MAX_ANGLES, nothing that would change data."""
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for a in planned:
        q = re.sub(r"\s+", " ", (a.get("question") or "")).strip()
        key = re.sub(r"[^a-z0-9]", "", q.lower())
        if len(q) < 8 or key in seen or unsafe_request(q):
            continue
        seen.add(key)
        out.append({"question": q[:240], "purpose": (a.get("purpose") or "").strip()[:160]})
        if len(out) == MAX_ANGLES:
            break
    if len(out) >= 2:
        return out, True
    extra = [x for x in fallback_angles(question, examples) if re.sub(r"[^a-z0-9]", "", x["question"].lower()) not in seen]
    return (out + extra)[:MAX_ANGLES], False


def _numbers_of(section: dict[str, Any]) -> list[float]:
    return [float(n) for i in section.get("insights") or [] for n in i.get("numbers", []) if isinstance(n, (int, float))]


def _grounded(text: str, section: dict[str, Any]) -> bool:
    rows = section.get("rows") or []
    facts = compute_facts(section.get("columns") or [], section.get("types") or [], rows)
    return summary_is_grounded(text, rows, facts, _numbers_of(section))


def build_report(draft: dict[str, Any] | None, sections: list[dict[str, Any]]) -> dict[str, Any]:
    """Keep what the evidence supports; fill the rest from computed insights. Every finding names its angle."""
    done = [(i, s) for i, s in enumerate(sections, 1) if s.get("status") == "completed"]
    draft = draft or {}
    findings: list[dict[str, Any]] = []
    dropped: list[str] = []
    for f in draft.get("findings") or []:
        text, k = (f.get("text") or "").strip(), int(f.get("angle") or 0)
        if not text:
            continue
        cited = sections[k - 1] if 1 <= k <= len(sections) and sections[k - 1].get("status") == "completed" else None
        if cited is not None and _grounded(text, cited):
            findings.append({"text": text, "angle": k, "source": "model"})
            continue
        other = next((i for i, s in done if _grounded(text, s)), None)    # right numbers, wrong citation: re-cite
        if other is not None:
            findings.append({"text": text, "angle": other, "source": "model"})
        else:
            dropped.append(text)
    have = {f["text"] for f in findings}
    for i, s in done:                         # every angle contributes at least its top computed insight
        if len(findings) >= 6:
            break
        if not any(f["angle"] == i for f in findings):
            top = next((x for x in s.get("insights") or [] if not x.get("caveat")), None)
            text = top["text"] if top else (s.get("summary") or "")
            if text and text not in have:
                findings.append({"text": text, "angle": i, "source": "computed"})
                have.add(text)
    union = {"columns": [], "types": [], "rows": [r for _, s in done for r in s.get("rows") or []],
             "insights": [x for _, s in done for x in s.get("insights") or []]}
    headline = (draft.get("headline") or "").strip()
    headline_source = "model"
    if not headline or not summary_is_grounded(headline, union["rows"], {}, _numbers_of(union)):
        headline_source = "computed"
        tops = [f["text"] for f in findings[:2]]
        headline = " ".join(tops) if tops else "No angle of this analysis returned data."
    caveats: list[str] = []
    for _, s in done:
        for x in s.get("insights") or []:
            if x.get("caveat") and x["text"] not in caveats:
                caveats.append(x["text"])
    for c in draft.get("caveats") or []:
        c = (c or "").strip()
        if c and c not in caveats and summary_is_grounded(c, union["rows"], {}, _numbers_of(union)):
            caveats.append(c)
    failed = [s["question"] for s in sections if s.get("status") != "completed"]
    if failed:
        caveats.append(f"{len(failed)} of {len(sections)} angles returned no confirmed result: {'; '.join(failed)}.")
    nxt = [q.strip() for q in draft.get("next_questions") or [] if q and q.strip()][:3]
    return {"headline": headline, "headline_source": headline_source, "findings": findings[:6], "caveats": caveats[:6],
            "next_questions": nxt, "dropped": dropped}
