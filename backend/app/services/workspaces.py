"""Datasets served by this API. Each lives in its own PostgreSQL schema (read-only for analyst_ro) and gets its own catalog,
agent graph and prompt notes. Only datasets whose schema actually has tables are served."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class DatasetMeta:
    id: str                    # = PostgreSQL schema name
    title: str
    description: str
    source: str
    license: str
    citation: str
    period: str
    currency: str
    notes: str                 # dataset-specific rules for the agent prompt
    examples: list[str] = field(default_factory=list)
    quality_notes: list[str] = field(default_factory=list)


META: dict[str, DatasetMeta] = {
    "retail": DatasetMeta(
        id="retail", title="UCI Online Retail",
        description="One year of transactions of a UK online gift retailer: 541,909 invoice lines, 4,372 customers, 38 countries.",
        source="https://archive.ics.uci.edu/dataset/352/online+retail", license="CC BY 4.0",
        citation="Chen, D. (2015). Online Retail [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5BW33",
        period="2010-12-01 to 2011-12-09", currency="GBP",
        notes="""- Prefer the view sales for revenue, best sellers, customer spend and country sales (valid sales only). It ALREADY has
  the columns invoice_no, invoice_date, customer_id, country (the country name), stock_code, description, quantity,
  unit_price, line_total: filter and group it directly; don't join it to other tables for those.
- Money is GBP: ROUND(x, 2). Name computed columns clearly (revenue_gbp, order_count).
- Trends: GROUP BY date_trunc('month', invoice_date). Orders = COUNT(DISTINCT invoice_no).
- Customer-level answers: WHERE customer_id IS NOT NULL.
- Text values in the data have exact spellings (country 'United Kingdom', 'EIRE'; product descriptions upper case).""",
        examples=["Which 10 products generated the most revenue?", "What was the monthly revenue trend in 2011?",
                  "How much did customers in the UK spend in total?", "Monthly revenue for the top 5 countries outside the United Kingdom",
                  "Orders by weekday and hour of day", "Who are the top 5 customers by total spend?"],
        quality_notes=[
            "About a quarter of invoice lines have no customer id (guest buyers); customer-level answers exclude them.",
            "Cancellations are separate invoices starting with 'C' and have negative quantities; the sales view excludes them.",
            "Non-product codes (postage, manual adjustments, bank charges) are flagged as services and excluded from sales.",
            "Products can have several descriptions in the raw data; the most frequent one is used.",
            "Timestamps are the shop's local UK time; the last month (December 2011) is partial.",
        ]),
    "chinook": DatasetMeta(
        id="chinook", title="Chinook music store",
        description="A digital music store: artists, albums, tracks, genres, playlists, customers, employees and invoices.",
        source="https://github.com/lerocha/chinook-database", license="MIT (Luis Rocha)",
        citation="Chinook Database by Luis Rocha, https://github.com/lerocha/chinook-database", period="2021-2025 invoices", currency="USD",
        notes="""- Revenue = SUM(invoice_line.unit_price * invoice_line.quantity), or SUM(invoice.total) per invoice. Money is USD: ROUND(x, 2).
- Track details: track -> album -> artist; track.genre_id -> genre; track.media_type_id -> media_type.
- Customer country is customer.country; sales by country can use invoice.billing_country.
- Employees: customer.support_rep_id -> employee.employee_id; employee.reports_to is the manager.
- Durations are in milliseconds (track.milliseconds); minutes = milliseconds / 60000.0.""",
        examples=["Which 5 artists have the most tracks?", "Total sales by genre", "Which country's customers spent the most?",
                  "Monthly revenue in 2024", "Which employee supports the customers with the highest total spend?",
                  "Average track length in minutes by genre"],
        quality_notes=["Small reference dataset (412 invoices, 3,503 tracks); invoice dates were shifted to recent years by the maintainer."]),
    "northwind": DatasetMeta(
        id="northwind", title="Northwind traders",
        description="Microsoft's classic trading company: orders, order details, products, categories, suppliers, customers, employees, shippers.",
        source="https://github.com/pthom/northwind_psql", license="Ms-PL (Microsoft)",
        citation="Northwind sample database (Microsoft); PostgreSQL port by pthom", period="1996-07 to 1998-05 orders", currency="USD",
        notes="""- Sales amount = order_details.unit_price * order_details.quantity * (1 - order_details.discount). ROUND(x::numeric, 2).
- Orders: orders.order_date; orders.ship_via -> shippers.shipper_id; orders.employee_id -> employees.employee_id.
- Products: products.category_id -> categories; products.supplier_id -> suppliers. discontinued = 1 means discontinued.
- Customer ids are 5-letter codes (e.g. 'ALFKI'); countries are names like 'USA', 'UK', 'Germany'.""",
        examples=["Top 10 products by sales amount", "Sales by category", "Which employee has the most orders?",
                  "Monthly sales in 1997", "Which customers ordered the most in Germany?", "Average freight cost by shipper"],
        quality_notes=["Real-world-looking but fictional; real types for prices (rounding needed)."]),
    "pagila": DatasetMeta(
        id="pagila", title="Pagila DVD rental",
        description="A DVD rental chain (PostgreSQL port of Sakila): films, actors, categories, inventory, rentals, payments, customers, stores.",
        source="https://github.com/devrimgunduz/pagila", license="PostgreSQL License",
        citation="Pagila by Devrim Gündüz (port of MySQL Sakila), https://github.com/devrimgunduz/pagila", period="2022-2024 rentals and payments",
        currency="USD",
        notes="""- Revenue = SUM(payment.amount); payments are by payment_date and link to customer, staff and rental.
- Rentals: rental.inventory_id -> inventory -> film; inventory.store_id is the store.
- Film category: film_category (film_id, category_id) -> category.name. Actors: film_actor -> actor.
- Customer location: customer.address_id -> address -> city -> country.
- Ready-made views exist: sales_by_film_category, sales_by_store, film_list, customer_list, actor_info.""",
        examples=["Top 10 most rented films", "Revenue by film category", "Which actors appear in the most films?",
                  "Monthly revenue in 2022", "Revenue per store", "Which countries have the most customers?"],
        quality_notes=["Loaded from upstream with two PostgreSQL 17 compatibility changes (uuid default, a stored instead of "
                       "virtual generated column); the film_embedding table (needs pgvector) is not loaded."]),
}


@dataclass
class Workspace:
    """Everything one dataset needs at runtime."""
    meta: DatasetMeta
    catalog: Any            # schema_inspector.Catalog
    tools: Any              # data_tools.DataTools
    runner: Any             # agents.runner.AnalysisRunner

META["bookings"] = DatasetMeta(
    id="bookings", title="Airline bookings",
    description="Postgres Professional's airline demo: one month (Aug 2017) of Russian domestic flights with bookings, tickets, "
                "fares, boarding passes, airports, aircraft and seats.",
    source="https://postgrespro.com/community/demodb", license="Postgres Professional demo (free for learning/testing)",
    citation="Airlines demo database, Postgres Professional", period="2016-08 to 2017-09 (scheduled), data as of 2017-08-15", currency="RUB",
    notes="""- Use the views airports (airport_code, airport_name, city, timezone) and aircrafts (aircraft_code, model, range) for names.
- A booking (bookings.book_ref) has tickets; a ticket has flight segments in ticket_flights (fare_conditions, amount).
- PRICES are only in ticket_flights.amount (per ticket per flight). Fare class = ticket_flights.fare_conditions
  ('Economy', 'Comfort', 'Business').
- seats is the aircraft SEAT MAP (aircraft_code, seat_no, fare_conditions): it has no ticket_no and no price. Join it to
  flights by aircraft_code only to count seats per aircraft/class.
- The seat a passenger got is in boarding_passes (ticket_no, flight_id, seat_no, boarding_no):
  ticket_flights tf LEFT JOIN boarding_passes bp ON bp.ticket_no = tf.ticket_no AND bp.flight_id = tf.flight_id
- Flight details for a fare: ticket_flights tf JOIN flights f ON f.flight_id = tf.flight_id.
- flights: flight_no, departure_airport/arrival_airport (airport codes), scheduled_departure, actual_departure, status, aircraft_code.
- Revenue = SUM(ticket_flights.amount) or SUM(bookings.total_amount), in RUB. flights_v is a convenience view with city names.
- Flight status values: 'Scheduled', 'On Time', 'Delayed', 'Departed', 'Arrived', 'Cancelled'.""",
    examples=["Which 5 airports have the most departing flights?", "How many flights were cancelled?", "Revenue by fare class",
              "Which aircraft model flies the most flights?", "Average flight delay in minutes by departure airport",
              "How many passengers flew from Moscow to Saint Petersburg?"],
    quality_notes=["The data is a snapshot: 'now' in this database is 2017-08-15 18:00 (+03).", "Airport and aircraft names "
                   "are stored as JSON translations; the views show the English names."])

_BIRD = {
    "superhero": ("BIRD · Superheroes", "Superheroes with publishers, races, genders, alignments, colours, powers and attributes.",
                  ["How many superheroes have blue eyes?", "Which publisher has the most superheroes?", "List the powers of Spider-Man"]),
    "student_club": ("BIRD · Student club", "A university student club: members, majors, events, attendance, budgets, expenses and income.",
                     ["How many members attended the 'Women's Soccer' event?", "What was the total amount spent on food?",
                      "Which major has the most members?"]),
    "toxicology": ("BIRD · Toxicology (molecules)", "Molecules, their atoms and bonds, with carcinogenic labels.",
                   ["How many molecules are carcinogenic?", "What is the most common element?", "How many double bonds are there?"]),
    "thrombosis_prediction": ("BIRD · Thrombosis (clinical)", "Anonymised patients, laboratory tests and special examinations for thrombosis.",
                              ["How many female patients are there?", "How many patients were diagnosed with SLE?",
                               "What is the average age of patients with thrombosis?"]),
    "california_schools": ("BIRD · California schools", "California public schools: FRPM (free/reduced meals) data, SAT scores and school details.",
                           ["Which county has the most schools?", "Which school has the highest average SAT math score?",
                            "How many charter schools are in Los Angeles?"]),
    "formula_1": ("BIRD · Formula 1", "Formula 1 history: races, circuits, drivers, constructors, results, qualifying, lap and pit-stop times.",
                  ["Which driver has won the most races?", "How many races were held in 2009?", "Which circuit hosted the most races?"]),
    "debit_card_specializing": ("BIRD · Debit card (gas stations)", "Customers, gas stations, products, transactions and monthly consumption.",
                                ["How many customers are in the SME segment?", "Which country has the most gas stations?",
                                 "What was the total consumption in 2012?"]),
    "financial": ("BIRD · Czech bank (financial)", "A Czech bank: accounts, clients, districts, loans, cards, orders and transactions (1993-1998).",
                  ["How many loans are still running?", "Which district has the most clients?", "What is the average loan amount?"]),
}
# meanings the column comments don't spell out, seen to go wrong live
_BIRD_NOTES = {
    "formula_1": """
- driver_standings.points / wins and constructor_standings.points / wins are RUNNING season totals after each race (one row
  per race): never SUM them across rows. A season's totals are the row of that year's LAST race (MAX(races.round) per year).
- Champions, championships, titles: use season_champions (drivers) or season_constructor_champions (teams), one row per year.
  Titles of a driver = COUNT(*) there; how many different drivers won = COUNT(DISTINCT driver_id).
- Race wins (Grand Prix wins) are something else: COUNT(*) FROM results WHERE position = 1, never from the standings tables.
- Drivers' names are forename and surname (drivers has no name column); constructors.name is a TEAM name. Drivers connect to
  constructors only through results or qualifying (driver_id and constructor_id on the same row).""",
}
for _db, (_title, _desc, _ex) in _BIRD.items():
    META[f"bird_{_db}"] = DatasetMeta(
        id=f"bird_{_db}", title=_title, description=_desc, source="https://bird-bench.github.io", license="CC BY-SA 4.0",
        citation="Li et al., 'Can LLM Already Serve as A Database Interface? A BIg Bench for Large-Scale Database Grounded "
                 "Text-to-SQLs' (BIRD), NeurIPS 2023", period="", currency="",
        notes="""- This is a BIRD benchmark database converted from SQLite. Column comments explain what each column and its codes mean;
  read them. Names were converted to snake_case (the original name is in the comment).
- Values are often codes or abbreviations: use find_value or distinct_values before filtering on text.""" + _BIRD_NOTES.get(_db, ""),
        examples=_ex, quality_notes=["Converted from SQLite: column types were inferred from the values; keys kept where the data satisfies them."])


def meta_for(schema: str) -> DatasetMeta:
    return META.get(schema) or DatasetMeta(id=schema, title=schema, description=f"Schema {schema}", source="", license="", citation="",
                                           period="", currency="", notes="")


def info(m: DatasetMeta, tables: dict[str, int], limits: dict[str, Any], models: dict[str, str], workflow: list[dict[str, str]]) -> dict[str, Any]:
    return {"id": m.id, "name": m.title, "title": m.title, "description": m.description, "source": m.source, "license": m.license,
            "citation": m.citation, "period": m.period, "currency": m.currency, "tables": tables, "limits": limits,
            "quality_notes": m.quality_notes, "examples": m.examples, "workflow": workflow, "models": models}
