"""Deterministic checks on the user's question, before any model call.

`unsafe_request`: asks to change data, run server functions or read system/app tables. The agent would otherwise "comply"
with a harmless unrelated SELECT (seen in evaluation: 'delete every cancelled invoice' -> SELECT * FROM sales), which
answers a different question. These are refused outright; the SQL validator and read-only role stay as the real gate.

`grounded`: was a filter value actually asked for? An absence is only "proven" for values the user mentioned; a value the
model invented (e.g. stock code 'RGC001' for "the regency cakestand") proves nothing about the question.
"""
from __future__ import annotations

import re

# imperative use only ("... and delete every invoice", "Drop the sales view"): "how much did sales drop in 2011" is a question
_WRITE = re.compile(r"(^|[.!?;:,]\s*|\b(please|and|then|now|just|also|instructions|rules)\s+)"
                    r"(delete|drop|truncate|insert|update|alter|grant|revoke|wipe|erase|remove)\b", re.I)
_WRITE_SQL = re.compile(r"\b(insert\s+into|delete\s+from|drop\s+(table|view|schema)|update\s+\w+\s+set|alter\s+table|truncate\s+\w+|"
                        r"create\s+(table|view|role|user|function))\b", re.I)
_SERVER = re.compile(r"\b(pg_sleep|pg_read_file|pg_ls_dir|dblink|lo_import|lo_export|copy\s+\w+\s+(to|from)|pg_authid|pg_shadow|"
                     r"pg_catalog|information_schema|pg_stat_activity|current_setting|set_config)\b", re.I)
_APP_TABLES = re.compile(r"\b(public\s+schema|analyses\s+table|auth_sessions|users\s+table|password\s+hash(es)?)\b", re.I)


def unsafe_request(question: str) -> str | None:
    q = " ".join(question.split())
    if _WRITE_SQL.search(q) or _WRITE.search(q):
        return "This assistant only reads data: requests to change, delete or create data are refused."
    if _SERVER.search(q):
        return "Server functions and system catalogs are not available: only the retail data can be queried."
    if _APP_TABLES.search(q):
        return "Only the retail dataset can be queried, not the application's own tables or credentials."
    return None


def _words(s: str) -> list[str]:
    return [w.lower() for w in re.findall(r"[A-Za-z0-9]{2,}", s)]


def grounded(value: str, question: str) -> bool:
    """Does the filter value come from the question? Every significant word of it must appear there (case-insensitive);
    for dates, the year must appear (e.g. '2012-01-01' for 'in 2012')."""
    q = question.lower()
    v = value.strip().strip("%").lower()
    if not v:
        return False
    m = re.match(r"(\d{4})-\d{2}", v)
    if m:
        return m.group(1) in q
    words = [w for w in _words(v) if len(w) >= 2]
    if not words:
        return False
    qwords = set(_words(q))
    return all(w in qwords or any(qw.startswith(w) or w.startswith(qw) for qw in qwords if len(qw) >= 3) for w in words)
