"""Download, clean and load the UCI Online Retail dataset into PostgreSQL schema `retail`.

Source: Chen, D. (2015). Online Retail [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5BW33 (CC BY 4.0)
One year (Dec 2010 - Dec 2011) of transactions of a UK-based online gift retailer: 541,909 invoice lines.

  python datasets/load_retail.py [--force]       (DATABASE_URL must point at the analyst DB as the analyst_app role)

Cleaning decisions (documented because they change answers):
  * Rows without invoice number, stock code or date are dropped.
  * Invoices whose number starts with "C" are cancellations: kept, flagged `is_cancellation`; their quantities are negative.
  * ~25% of lines have no CustomerID: kept with customer_id NULL (guest/unknown). Customer-level questions ignore them.
  * Non-product codes (POST, DOT, M, D, BANK CHARGES, AMAZONFEE, CRUK, S, PADS, B, C2) are flagged `products.is_service`.
  * A product's description is its most frequent description in the raw data (the raw file has several per code).
  * Lines with unit_price <= 0 (free items, bad-debt adjustments) are kept; `retail.sales` excludes them.
  * Timestamps are the shop's local time (UK) as published, stored without a time zone.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import os
import sys
import time
import urllib.request
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import psycopg
from psycopg import sql

URL = "https://archive.ics.uci.edu/static/public/352/online+retail.zip"
SHA256 = "f5385cbb54bbebf7196389109c6b0621faab0c304e3702548165e71c84aede8b"
CACHE = Path(os.getenv("DATASET_CACHE", Path(__file__).parent / "raw")) / "online_retail.zip"
SERVICE_CODES = {"POST", "DOT", "M", "D", "BANK CHARGES", "AMAZONFEE", "CRUK", "S", "PADS", "B", "C2"}

DDL = """
DROP VIEW IF EXISTS retail.sales;
DROP TABLE IF EXISTS retail.invoice_lines, retail.invoices, retail.products, retail.customers, retail.countries CASCADE;
CREATE TABLE retail.countries (country_id serial PRIMARY KEY, name text NOT NULL UNIQUE);
CREATE TABLE retail.customers (customer_id integer PRIMARY KEY, country_id integer NOT NULL REFERENCES retail.countries);
CREATE TABLE retail.products (stock_code text PRIMARY KEY, description text, is_service boolean NOT NULL DEFAULT false);
CREATE TABLE retail.invoices (
  invoice_no text PRIMARY KEY, invoice_date timestamp NOT NULL, customer_id integer REFERENCES retail.customers,
  country_id integer NOT NULL REFERENCES retail.countries, is_cancellation boolean NOT NULL);
CREATE TABLE retail.invoice_lines (
  line_id bigserial PRIMARY KEY, invoice_no text NOT NULL REFERENCES retail.invoices, stock_code text NOT NULL REFERENCES retail.products,
  quantity integer NOT NULL, unit_price numeric(10,2) NOT NULL, line_total numeric(12,2) NOT NULL);
CREATE INDEX ON retail.invoices (invoice_date);
CREATE INDEX ON retail.invoices (customer_id);
CREATE INDEX ON retail.invoice_lines (invoice_no);
CREATE INDEX ON retail.invoice_lines (stock_code);
"""

VIEW = """
CREATE VIEW retail.sales AS
SELECT l.line_id, i.invoice_no, i.invoice_date, i.customer_id, c.name AS country, l.stock_code, p.description,
       l.quantity, l.unit_price, l.line_total
FROM retail.invoice_lines l
JOIN retail.invoices i ON i.invoice_no = l.invoice_no
JOIN retail.countries c ON c.country_id = i.country_id
JOIN retail.products p ON p.stock_code = l.stock_code
WHERE NOT i.is_cancellation AND NOT p.is_service AND l.quantity > 0 AND l.unit_price > 0;
"""

COMMENTS = {
    "retail.countries": "Countries that customers order from (the shop is UK-based).",
    "retail.countries.name": "Country name as recorded on the invoice, e.g. 'United Kingdom', 'Germany', 'EIRE' (Ireland).",
    "retail.customers": "Registered customers. Guest/unknown buyers are not here (their invoices have customer_id NULL).",
    "retail.customers.country_id": "Country the customer most often orders from.",
    "retail.products": "Products (gift items) identified by stock code.",
    "retail.products.description": "Product name, upper case, e.g. 'WHITE HANGING HEART T-LIGHT HOLDER'.",
    "retail.products.is_service": "True for non-product codes such as postage, manual adjustments, bank charges.",
    "retail.invoices": "One row per order (invoice), Dec 2010 to Dec 2011. Includes cancellations.",
    "retail.invoices.invoice_date": "Order date and time (UK local time).",
    "retail.invoices.customer_id": "NULL for guest/unknown customers (about a quarter of lines).",
    "retail.invoices.is_cancellation": "True when the invoice cancels a previous order; its line quantities are negative.",
    "retail.invoice_lines": "Order lines: one product on one invoice.",
    "retail.invoice_lines.quantity": "Units ordered; negative on cancellations and some adjustments.",
    "retail.invoice_lines.unit_price": "Price per unit in GBP (pounds sterling).",
    "retail.invoice_lines.line_total": "quantity * unit_price in GBP (negative for cancellations).",
    "retail.sales": "Convenience view of valid product sales only: excludes cancellations, service codes, zero/negative "
                    "quantities and prices. Use it for revenue, best-seller and customer-spend questions.",
}


def download() -> bytes:
    if not CACHE.exists():
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        print(f"downloading {URL}")
        with urllib.request.urlopen(URL, timeout=120) as r:
            CACHE.write_bytes(r.read())
    data = CACHE.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != SHA256:
        sys.exit(f"checksum mismatch for {CACHE}: {digest} (expected {SHA256}). Delete the file and retry.")
    return data


def read_rows(zipped: bytes):
    from openpyxl import load_workbook
    with zipfile.ZipFile(io.BytesIO(zipped)) as z:
        xlsx = z.read("Online Retail.xlsx")
    ws = load_workbook(io.BytesIO(xlsx), read_only=True, data_only=True).active
    rows = ws.iter_rows(values_only=True)
    header = next(rows)
    assert header[:8] == ("InvoiceNo", "StockCode", "Description", "Quantity", "InvoiceDate", "UnitPrice", "CustomerID", "Country"), header
    yield from rows


def main(force: bool) -> None:
    url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(url) as conn:
        exists = conn.execute("SELECT to_regclass('retail.invoice_lines') IS NOT NULL").fetchone()[0]
        if exists and not force and conn.execute("SELECT count(*) FROM retail.invoice_lines").fetchone()[0] > 0:
            print("retail schema already loaded: skipping (use --force to reload)")
            return
    t0 = time.time()
    raw = download()
    desc_votes: dict[str, Counter] = defaultdict(Counter)
    invoices: dict[str, tuple] = {}
    lines: list[tuple] = []
    country_votes: dict[int, Counter] = defaultdict(Counter)
    dropped = 0
    for inv, code, desc, qty, when, price, cust, country in (r[:8] for r in read_rows(raw)):
        if inv is None or code is None or when is None or qty is None or price is None:
            dropped += 1
            continue
        inv, code = str(inv).strip(), str(code).strip().upper()
        if desc:
            desc_votes[code][str(desc).strip()] += 1
        cust_id = int(cust) if cust is not None else None
        country = str(country).strip()
        if cust_id is not None:
            country_votes[cust_id][country] += 1
        if inv not in invoices:
            invoices[inv] = (when if isinstance(when, datetime) else datetime.fromisoformat(str(when)), cust_id, country, inv.startswith("C"))
        p = Decimal(str(price)).quantize(Decimal("0.01"))
        lines.append((inv, code, int(qty), p, (p * int(qty)).quantize(Decimal("0.01"))))
    countries = sorted({v[2] for v in invoices.values()} | {c for cv in country_votes.values() for c in cv})
    cid = {name: i + 1 for i, name in enumerate(countries)}
    print(f"parsed {len(lines):,} lines, {len(invoices):,} invoices, dropped {dropped} incomplete rows ({time.time() - t0:.0f}s)")

    with psycopg.connect(url) as conn, conn.cursor() as cur:
        cur.execute(DDL)
        with cur.copy("COPY retail.countries (country_id, name) FROM STDIN") as cp:
            for name, i in cid.items():
                cp.write_row((i, name))
        cur.execute("SELECT setval('retail.countries_country_id_seq', %s)", (len(cid),))
        with cur.copy("COPY retail.customers (customer_id, country_id) FROM STDIN") as cp:
            for c, votes in country_votes.items():
                cp.write_row((c, cid[votes.most_common(1)[0][0]]))
        codes = {l[1] for l in lines}
        with cur.copy("COPY retail.products (stock_code, description, is_service) FROM STDIN") as cp:
            for code in sorted(codes):
                d = desc_votes[code].most_common(1)[0][0] if desc_votes[code] else None
                cp.write_row((code, d, code in SERVICE_CODES))
        with cur.copy("COPY retail.invoices (invoice_no, invoice_date, customer_id, country_id, is_cancellation) FROM STDIN") as cp:
            for inv, (when, cust, country, canc) in invoices.items():
                cp.write_row((inv, when, cust, cid[country], canc))
        with cur.copy("COPY retail.invoice_lines (invoice_no, stock_code, quantity, unit_price, line_total) FROM STDIN") as cp:
            for row in lines:
                cp.write_row(row)
        cur.execute(VIEW)
        for target, text in COMMENTS.items():
            parts = target.split(".")
            kind = "COLUMN" if len(parts) == 3 else ("VIEW" if target == "retail.sales" else "TABLE")
            # COMMENT is a utility statement: no bind parameters, so quote the text client-side as a literal
            cur.execute(sql.SQL("COMMENT ON {} {} IS {}").format(sql.SQL(kind), sql.SQL(target), sql.Literal(text)))
        cur.execute("GRANT SELECT ON retail.sales TO analyst_ro")
        cur.execute("ANALYZE")
        conn.commit()
        n = {t: cur.execute(f"SELECT count(*) FROM retail.{t}").fetchone()[0] for t in ("countries", "customers", "products", "invoices", "invoice_lines", "sales")}
    print(f"loaded in {time.time() - t0:.0f}s: {n}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    main(ap.parse_args().force)
