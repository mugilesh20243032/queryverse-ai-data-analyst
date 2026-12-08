"""Load classic sample databases into their own PostgreSQL schemas, read-only for the analyst role.

  python datasets/load_samples.py [--force] [--only chinook,northwind,pagila]
  (DATABASE_URL must point at the analyst DB as the analyst_app role, which owns the schemas it creates)

Each dataset is downloaded from a pinned URL, checked against a SHA-256, cached, and loaded into schema <name> inside ONE
transaction (a failure leaves nothing half-loaded). The upstream scripts are written for their own database / the public
schema, so the runner:
  * skips psql meta-commands (\\c ...), CREATE/DROP DATABASE, SET, OWNER/GRANT, schema and extension statements;
  * runs everything with search_path = <schema>, and rewrites `public.` to `<schema>.` for pg_dump scripts (pagila);
  * streams `COPY ... FROM stdin` blocks with psycopg's COPY support;
  * drops objects that need extensions this server doesn't have (pagila's film_embedding needs pgvector).
Then it adds short table comments (they become schema documentation for the model), grants USAGE/SELECT to analyst_ro and
runs ANALYZE so row estimates are right.

Licences: Chinook (MIT, Luis Rocha) · Northwind (Microsoft Public License, Ms-PL; PostgreSQL port by pthom) ·
Pagila (PostgreSQL License, Devrim Gündüz; port of MySQL's Sakila) · Airlines demo "bookings" (Postgres Professional,
free to use for learning and testing; https://postgrespro.com/community/demodb).
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
import time
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import psycopg
from psycopg import sql

CACHE = Path(os.getenv("DATASET_CACHE", Path(__file__).parent / "raw"))
RO_ROLE = os.getenv("READONLY_ROLE", "analyst_ro")

SAMPLES: dict[str, dict] = {
    "chinook": {
        "files": [("https://raw.githubusercontent.com/lerocha/chinook-database/master/ChinookDatabase/DataSources/Chinook_PostgreSql.sql",
                   "e3fde5c1a5b51a2a91429a702c9ca6e69ba56e6c7f5e112724d70c3d03db695e")],
        "rewrite_public": False, "drop": [],
        "comments": {
            "artist": "Music artists.", "album": "Albums; each belongs to one artist.",
            "track": "Songs. unit_price in USD; milliseconds = duration. Linked to album, genre and media type.",
            "genre": "Music genres (Rock, Jazz, ...).", "media_type": "File formats (MPEG audio file, AAC, ...).",
            "playlist": "Playlists.", "playlist_track": "Which tracks are on which playlist (many-to-many).",
            "customer": "Store customers; support_rep_id is the employee who supports them.",
            "employee": "Store employees; reports_to is the manager's employee_id.",
            "invoice": "Customer purchases (2021-2025). total = invoice amount in USD; billing_country is where the customer is billed.",
            "invoice_line": "One track on one invoice: revenue = unit_price * quantity.",
        },
    },
    "northwind": {
        "files": [("https://raw.githubusercontent.com/pthom/northwind_psql/master/northwind.sql",
                   "0ee30c01ba282f7194f38bf7f99cd6be0470b7ee5f67d0f7ca41fb058d735e0c")],
        "rewrite_public": False, "drop": [],
        "comments": {
            "orders": "Customer orders, 1996-1998. ship_via references shippers.shipper_id; freight is the shipping cost.",
            "order_details": "Products on an order. Sales amount = unit_price * quantity * (1 - discount).",
            "products": "Products with list unit_price, stock levels; discontinued = 1 for discontinued items.",
            "categories": "Product categories (Beverages, Condiments, ...).", "suppliers": "Product suppliers.",
            "customers": "Customer companies (customer_id is a 5-letter code).", "employees": "Sales employees; reports_to = manager.",
            "shippers": "Shipping companies.", "territories": "Sales territories, each in a region.", "region": "Sales regions.",
            "employee_territories": "Which employee covers which territory.", "us_states": "US states reference table.",
            "customer_demographics": "Customer demographic types (mostly empty).", "customer_customer_demo": "Customer to demographic link (mostly empty).",
        },
    },
    "bookings": {
        # Postgres Professional's airline demo (small: one month of flights, Aug 2017). Already uses schema "bookings".
        "files": [("https://edu.postgrespro.com/demo-small-en.zip", "ea70bc6382a91345ac3b91de3ed92934853495653374ebf60589a19453030c00",
                   "demo-small-en-20170815.sql")],
        "rewrite_public": False, "drop": [],
        # the aircrafts/airports views translate names through lang() = current_setting('bookings.lang'), a database-level
        # setting we can't rely on: pin it to English
        "replace": [("current_setting('bookings.lang')", "'en'::text")],
        "comments": {
            "bookings": "A booking (book_ref) can cover several passengers/tickets; total_amount in RUB.",
            "tickets": "One passenger's ticket within a booking (passenger_name, contact_data).",
            "ticket_flights": "Flight segments on a ticket: fare_conditions (Economy/Comfort/Business) and amount in RUB.",
            "flights": "Scheduled flights: flight_no, departure/arrival airports, scheduled and actual times, status, aircraft_code.",
            "boarding_passes": "Boarding pass per ticket flight with seat_no.",
            "airports_data": "Airports (raw, names as JSON translations). Prefer the airports view for names.",
            "aircrafts_data": "Aircraft models (raw JSON). Prefer the aircrafts view.", "seats": "Seats of each aircraft model with fare class.",
        },
    },
    "pagila": {
        "files": [("https://raw.githubusercontent.com/devrimgunduz/pagila/master/pagila-schema.sql",
                   "071ee940a73c8f4fad2997185788065291607e2c55559e3747959e8275391536"),
                  ("https://raw.githubusercontent.com/devrimgunduz/pagila/master/pagila-data.sql",
                   "a88efa94c7ae8bc9cf55def4efc9f164d064d5b9cd93f11719ba3b5ace1602f7")],
        "rewrite_public": True, "drop": ["film_embedding", "public.vector", "EXTENSION IF NOT EXISTS vector"],   # not "vector": tsvector!
        # upstream targets PostgreSQL 18; on 17 use the built-in v4 generator for the column DEFAULT (the data supplies every uuid)
        # and a VIRTUAL generated column becomes STORED (same values; virtual columns are new in 18)
        "replace": [("uuidv7()", "gen_random_uuid()"), (") VIRTUAL", ") STORED")],
        "comments": {
            "film": "Films available to rent; rental_rate and replacement_cost in USD; rating is an MPAA rating; length in minutes.",
            "actor": "Actors.", "film_actor": "Which actors appear in which film (many-to-many).",
            "category": "Film categories (Action, Comedy, ...).", "film_category": "Each film's category.",
            "language": "Film languages.", "inventory": "Physical copies of films held by each store.",
            "rental": "Each time a customer rented an inventory item (rental_date, return_date).",
            "payment": "Customer payments for rentals (amount in USD, payment_date); 2022-2024, partitioned by month.",
            "customer": "Customers; each belongs to a store and has an address.", "staff": "Store staff.",
            "store": "The two stores.", "address": "Street addresses; linked to a city.", "city": "Cities; linked to a country.",
            "country": "Countries.",
        },
    },
}

SKIP = re.compile(r"^\s*(SET\s|SELECT\s+pg_catalog\.set_config|CREATE\s+DATABASE|DROP\s+DATABASE|ALTER\s+DATABASE|ALTER\s+\w+(\s+\w+)?\s+.*\bOWNER\s+TO\b|"
                  r"CREATE\s+SCHEMA|ALTER\s+SCHEMA|COMMENT\s+ON\s+(SCHEMA|EXTENSION)|CREATE\s+EXTENSION|GRANT\s|REVOKE\s)", re.I | re.S)


def fetch(url: str, sha: str, member: str | None = None) -> str:
    path = CACHE / ("samples-" + hashlib.sha256(url.encode()).hexdigest()[:12] + "-" + url.rsplit("/", 1)[-1])
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        print(f"  downloading {url}")
        req = urllib.request.Request(url, headers={"User-Agent": "dataset-loader"})
        with urllib.request.urlopen(req, timeout=120) as r:
            path.write_bytes(r.read())
    data = path.read_bytes()
    got = hashlib.sha256(data).hexdigest()
    if got != sha:
        path.unlink(missing_ok=True)
        raise SystemExit(f"checksum mismatch for {url}: expected {sha}, got {got}. Upstream changed; review and update the pin.")
    if member:
        import io
        import zipfile
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return z.read(member).decode("utf-8")
    return data.decode("utf-8")


def script(text: str) -> Iterator[tuple[str, list[str] | None]]:
    """Split a psql script into (statement, copy_data_lines|None). Handles quotes, dollar quotes, comments and COPY blocks."""
    buf: list[str] = []
    quote, dollar, block = False, "", 0
    lines = iter(text.splitlines())
    for line in lines:
        if not buf and not quote and not dollar and not block:
            s = line.strip()
            if not s or s.startswith("--") or s.startswith("\\"):
                continue
        i, out = 0, []
        while i < len(line):
            ch = line[i]
            if block:
                if line.startswith("*/", i):
                    block -= 1
                    i += 2
                    continue
                if line.startswith("/*", i):
                    block += 1
                    i += 2
                    continue
                i += 1
                continue
            if dollar:
                if line.startswith(dollar, i):
                    out.append(dollar)
                    i += len(dollar)
                    dollar = ""
                    continue
                out.append(ch)
                i += 1
                continue
            if quote:
                out.append(ch)
                if ch == "'":
                    quote = False
                i += 1
                continue
            if line.startswith("--", i):
                break
            if line.startswith("/*", i):
                block = 1
                i += 2
                continue
            if ch == "'":
                quote = True
            elif ch == "$":
                m = re.match(r"\$[A-Za-z_0-9]*\$", line[i:])
                if m:
                    dollar = m.group(0)
                    out.append(dollar)
                    i += len(dollar)
                    continue
            elif ch == ";":
                stmt = ("\n".join(buf) + "\n" + "".join(out)).strip()
                buf, out = [], []
                if re.match(r"^COPY\s.+\sFROM\s+stdin$", stmt, re.I | re.S):
                    data = []
                    for d in lines:
                        if d == "\\.":
                            break
                        data.append(d)
                    yield stmt, data
                else:
                    yield stmt, None
                i += 1
                continue
            out.append(ch)
            i += 1
        rest_of_line = "".join(out)
        if rest_of_line.strip() or quote or dollar or (buf and rest_of_line):   # no empty fragment after a finished statement
            buf.append(rest_of_line)
    rest = "\n".join(buf).strip()
    if rest:
        yield rest, None


def load(conn: psycopg.Connection, name: str, spec: dict, force: bool) -> None:
    exists = conn.execute("SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                          "WHERE n.nspname = %s AND c.relkind IN ('r', 'p')", (name,)).fetchone()[0]
    if exists and not force:
        print(f"{name}: already loaded ({exists} tables), skipping (use --force to reload)")
        return
    t0 = time.time()
    texts = [fetch(*f) for f in spec["files"]]
    ident = sql.Identifier(name)
    with conn.transaction():
        conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(ident))
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(ident))
        conn.execute(sql.SQL("SET LOCAL search_path TO {}, pg_catalog").format(ident))
        conn.execute("SET LOCAL check_function_bodies = false")      # pg_dump creates functions before the tables they use
        ran = skipped = rows = 0
        with conn.cursor() as cur:
            for text in texts:
                for stmt, data in script(text):
                    if SKIP.match(stmt) or any(tok in stmt for tok in spec["drop"]):
                        skipped += 1
                        continue
                    if spec["rewrite_public"]:
                        stmt = stmt.replace("public.", f"{name}.")
                    for old, new in spec.get("replace", []):
                        stmt = stmt.replace(old, new)
                    if data is None:
                        cur.execute(stmt)
                    else:
                        with cur.copy(stmt) as cp:
                            for d in data:
                                cp.write(d + "\n")
                        rows += len(data)
                    ran += 1
        for table, text in spec["comments"].items():
            conn.execute(sql.SQL("COMMENT ON TABLE {}.{} IS {}").format(ident, sql.Identifier(table), sql.Literal(text)))
        ro = sql.Identifier(RO_ROLE)
        conn.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(ident, ro))
        conn.execute(sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA {} TO {}").format(ident, ro))
    conn.execute(sql.SQL("ANALYZE"))
    n = conn.execute("SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                     "WHERE n.nspname = %s AND c.relkind IN ('r', 'p') AND NOT c.relispartition", (name,)).fetchone()[0]
    print(f"{name}: {n} tables, {ran} statements, {rows:,} copied rows, {skipped} skipped, {time.time() - t0:.1f}s")


def main(force: bool, only: list[str] | None) -> None:
    url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(url, autocommit=True) as conn:
        for name, spec in SAMPLES.items():
            if only and name not in only:
                continue
            load(conn, name, spec, force)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--only", default="", help="comma-separated subset")
    a = ap.parse_args()
    try:
        main(a.force, [x for x in a.only.split(",") if x] or None)
    except psycopg.Error as e:
        print(f"load failed: {e}", file=sys.stderr)
        raise SystemExit(1) from e
