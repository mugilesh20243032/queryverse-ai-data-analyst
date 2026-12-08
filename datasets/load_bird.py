"""Load databases from the BIRD text-to-SQL benchmark (dev set) as datasets `bird_<db>`, and build eval sets from BIRD's own
questions.

  python datasets/load_bird.py [--force] [--only superhero,formula_1] [--evals]

BIRD (https://bird-bench.github.io, CC BY-SA 4.0) ships real-world SQLite databases with column descriptions and
1,534 natural-language questions with gold SQL. This script:
  * downloads dev.zip once (pinned SHA-256, cached), and opens the inner dev_databases.zip;
  * converts each selected SQLite database with the same importer users get in the UI (types inferred from the values,
    SQL-safe names with the original kept in a comment, verified primary/foreign keys, read-only grants);
  * adds BIRD's column descriptions as column comments (the agent reads them as schema documentation);
  * with --evals: transpiles BIRD's gold SQL from SQLite to PostgreSQL (sqlglot), renames identifiers the same way the
    importer did, keeps only queries that run and return rows, and writes evals/datasets/bird_<db>.jsonl. The question
    text includes BIRD's "evidence" hint, as in the benchmark.
The three largest dev databases (card_games, codebase_community, european_football_2: 0.26-0.6 GB each) are not loaded
by default; pass --only to load them.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, os.getenv("APP_DIR", "/app"))       # the importer lives in the backend package
from app.services.importer import read_sqlite, sanitize, write  # noqa: E402

URL = "https://bird-bench.oss-cn-beijing.aliyuncs.com/dev.zip"
SHA256 = "cdd6d19faeb45a23970b98d3ef6c40a87987c95459c2cf12076897a60cf5a630"
CACHE = Path(os.getenv("DATASET_CACHE", Path(__file__).parent / "raw"))
DEFAULT = ["superhero", "student_club", "toxicology", "thrombosis_prediction", "california_schools", "formula_1",
           "debit_card_specializing", "financial"]
EVALS_DIR = Path(os.getenv("EVALS_DIR", Path(__file__).resolve().parent.parent / "evals")) / "datasets"
PER_DB = 12


def fetch() -> Path:
    path = CACHE / "bird-dev.zip"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        print(f"downloading {URL} (346 MB, once)")
        tmp = path.with_suffix(".part")
        with urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "dataset-loader"}), timeout=600) as r, open(tmp, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
        tmp.rename(path)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    if h.hexdigest() != SHA256:
        path.unlink()
        raise SystemExit("checksum mismatch for BIRD dev.zip; review and update the pin")
    inner = CACHE / "bird-dev_databases.zip"
    if not inner.exists():
        with zipfile.ZipFile(path) as z:
            inner.write_bytes(z.read("dev_20240627/dev_databases.zip"))
            (CACHE / "bird-dev.json").write_bytes(z.read("dev_20240627/dev.json"))
    return inner


def descriptions(z: zipfile.ZipFile, db: str) -> dict[tuple[str, str], str]:
    out: dict[tuple[str, str], str] = {}
    prefix = f"dev_databases/{db}/database_description/"
    for name in z.namelist():
        if not name.startswith(prefix) or not name.endswith(".csv"):
            continue
        table = Path(name).stem.lower()
        raw = z.read(name)
        text = next((raw.decode(enc) for enc in ("utf-8-sig", "cp1252", "latin-1") if _decodes(raw, enc)), "")
        for row in csv.DictReader(io.StringIO(text)):
            col = (row.get("original_column_name") or "").strip()
            if not col:
                continue
            desc = " ".join(x.strip() for x in [row.get("column_description") or "", row.get("value_description") or ""] if x and x.strip())
            desc = desc.replace("commonsense evidence:", "").replace("\n", " ").strip()
            if desc:
                out[(table, col.lower())] = desc[:400]
    return out


def _decodes(raw: bytes, enc: str) -> bool:
    try:
        raw.decode(enc)
        return True
    except UnicodeDecodeError:
        return False


def load(dsn: str, z: zipfile.ZipFile, db: str, force: bool) -> None:
    import psycopg
    schema = f"bird_{db}"
    with psycopg.connect(dsn) as c:
        n = c.execute("SELECT count(*) FROM pg_class k JOIN pg_namespace s ON s.oid = k.relnamespace WHERE s.nspname = %s AND k.relkind = 'r'",
                      (schema,)).fetchone()[0]
    if n and not force:
        print(f"{schema}: already loaded ({n} tables), skipping")
        return
    t0 = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"{db}.sqlite"
        path.write_bytes(z.read(f"dev_databases/{db}/{db}.sqlite"))
        tables = read_sqlite(path)
    summary = write(dsn, schema, tables, ro_role=os.getenv("READONLY_ROLE", "analyst_ro"),
                    description=f"BIRD benchmark database '{db}' (dev set).", column_comments=descriptions(z, db),
                    progress=lambda m: print(f"  {schema}: {m}"))
    print(f"{schema}: {len(summary['tables'])} tables, {sum(summary['tables'].values()):,} rows, "
          f"{len(summary['primary_keys'])} PKs, {len(summary['foreign_keys'])} FKs, {time.time() - t0:.0f}s")


def to_postgres(sql_text: str, schema: str) -> str:
    import sqlglot
    from sqlglot import exp
    tree = sqlglot.parse_one(sql_text, read="sqlite")
    aliases = {t.alias_or_name.lower() for t in tree.find_all(exp.Table) if t.alias}
    for t in tree.find_all(exp.Table):
        t.set("this", exp.to_identifier(sanitize(t.name, "table")))
        t.set("db", exp.to_identifier(schema))
    for c in tree.find_all(exp.Column):
        c.set("this", exp.to_identifier(sanitize(c.name)))
        if c.table and c.table.lower() not in aliases:
            c.set("table", exp.to_identifier(sanitize(c.table, "table")))
    return tree.sql(dialect="postgres")


def build_evals(ro_dsn: str, dbs: list[str]) -> None:
    import psycopg
    questions = json.loads((CACHE / "bird-dev.json").read_text(encoding="utf-8"))
    EVALS_DIR.mkdir(parents=True, exist_ok=True)
    with psycopg.connect(ro_dsn, autocommit=True) as conn:
        for db in dbs:
            schema = f"bird_{db}"
            kept, tried = [], 0
            level = {"simple": "easy", "moderate": "medium", "challenging": "hard"}
            for q in (x for x in questions if x["db_id"] == db):
                if len(kept) >= PER_DB:
                    break
                tried += 1
                try:
                    gold = to_postgres(q["SQL"], schema)
                    rows = conn.execute(gold).fetchmany(2)
                except Exception:   # noqa: BLE001 - a gold query that doesn't survive transpiling is simply not used
                    continue
                if not rows or all(v is None for r in rows for v in r):
                    continue
                evidence = re.sub(r"`([^`]+)`", lambda m: sanitize(m.group(1)), q.get("evidence") or "").strip()   # renamed columns
                text = q["question"].strip() + (f" (Hint: {evidence})" if evidence else "")
                kept.append({"id": f"b{q['question_id']}", "level": level.get(q["difficulty"], "medium"), "question": text,
                             "gold": gold, "source": "BIRD dev (CC BY-SA 4.0), gold SQL transpiled from SQLite"})
            out = EVALS_DIR / f"{schema}.jsonl"
            out.write_text("".join(json.dumps(k, ensure_ascii=False) + "\n" for k in kept), encoding="utf-8")
            print(f"{out.name}: kept {len(kept)} of {tried} BIRD questions (gold SQL runs on PostgreSQL and returns rows)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--evals", action="store_true", help="also write evals/datasets/bird_<db>.jsonl from BIRD's questions")
    a = ap.parse_args()
    dbs = [x for x in a.only.split(",") if x] or DEFAULT
    dsn = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    with zipfile.ZipFile(fetch()) as z:
        for db in dbs:
            load(dsn, z, db, a.force)
    if a.evals:
        build_evals(os.environ["READONLY_DATABASE_URL"], dbs)


if __name__ == "__main__":
    main()
