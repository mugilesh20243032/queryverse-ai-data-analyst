"""Column meanings for the bundled datasets, checked against the data, and views for facts that take several steps.

  python datasets/describe.py [--check]     (DATABASE_URL: the analyst_app role, which owns the schemas)

The agent reads PostgreSQL comments as its documentation. Seen live (2026-12-20): BIRD describes
formula_1.driver_standings.position as "position or track of circuits" and .points as "how many points acquired in each
race"; they are the championship table after each race. "Who won the most championships?" then counted races led (121).

Runs after the loaders on every start and is idempotent: a dataset that isn't loaded is skipped. A text here REPLACES the
upstream one; a BIRD "Original name: X." prefix is kept. --check lists columns that still have no description.
"""
from __future__ import annotations

import argparse
import os
import re

import psycopg
from psycopg import sql

RO_ROLE = os.getenv("READONLY_ROLE", "analyst_ro")

# (schema, view) -> SELECT. A season whose last race has no standings yet (2017 here) has no champion and no row.
_SEASON_END = "(r.year, r.round) IN (SELECT year, MAX(round) FROM bird_formula_1.races GROUP BY year)"
VIEWS: dict[tuple[str, str], str] = {
    ("bird_formula_1", "season_champions"):
        "SELECT r.year, d.driver_id, d.forename, d.surname, s.points, s.wins AS race_wins FROM bird_formula_1.driver_standings s "
        "JOIN bird_formula_1.races r ON r.race_id = s.race_id JOIN bird_formula_1.drivers d ON d.driver_id = s.driver_id "
        f"WHERE s.position = 1 AND {_SEASON_END}",
    ("bird_formula_1", "season_constructor_champions"):
        "SELECT r.year, c.constructor_id, c.name, s.points, s.wins AS race_wins FROM bird_formula_1.constructor_standings s "
        "JOIN bird_formula_1.races r ON r.race_id = s.race_id "
        "JOIN bird_formula_1.constructors c ON c.constructor_id = s.constructor_id "
        f"WHERE s.position = 1 AND {_SEASON_END}",
}

_UPDATED = "When this row was last changed (technical)."
_FULLNAME = "First name. Full name = first_name + last_name."

# schema -> table -> (table text or None to keep the loader's, {column: text})
D: dict[str, dict[str, tuple[str | None, dict[str, str]]]] = {
    "retail": {
        "countries": (None, {"country_id": "Country id."}),
        "customers": (None, {"customer_id": "Customer number (there are no customer names in this data)."}),
        "products": (None, {"stock_code": "Product code."}),
        "invoices": (None, {"invoice_no": "Order number; starts with C for a cancellation.", "country_id": "Country of this order."}),
        "invoice_lines": (None, {"line_id": "Line id.", "invoice_no": "The order this line belongs to.", "stock_code": "The product ordered."}),
        "sales": (None, {
            "line_id": "Line id.", "invoice_no": "Order number: COUNT(DISTINCT invoice_no) = number of orders.",
            "invoice_date": "Order date and time.", "customer_id": "Customer number; NULL for guest buyers.", "country": "Country name.",
            "stock_code": "Product code.", "description": "Product name.", "quantity": "Units sold (always > 0 here).",
            "unit_price": "Price per unit in GBP.", "line_total": "Revenue of this line in GBP (quantity * unit_price)."}),
    },
    "chinook": {
        "album": (None, {"album_id": "Album id.", "title": "Album name.", "artist_id": "The artist who made the album."}),
        "artist": (None, {"artist_id": "Artist id.", "name": "Artist or band name."}),
        "customer": (None, {
            "customer_id": "Customer id.", "first_name": _FULLNAME, "last_name": "Last name.", "company": "Customer's company; NULL for most.",
            "address": "Street address.", "city": "Home city.", "state": "State or province; often NULL.", "country": "Home country.",
            "postal_code": "Postal code.", "phone": "Phone.", "fax": "Fax.", "email": "E-mail.",
            "support_rep_id": "The employee who supports this customer (employee.employee_id)."}),
        "employee": (None, {
            "employee_id": "Employee id.", "last_name": "Last name.", "first_name": _FULLNAME, "title": "Job title, e.g. Sales Support Agent.",
            "reports_to": "The manager's employee_id; NULL for the top manager.", "birth_date": "Date of birth.", "hire_date": "Date hired.",
            "address": "Street address.", "city": "City.", "state": "Province.", "country": "Country.", "postal_code": "Postal code.",
            "phone": "Phone.", "fax": "Fax.", "email": "E-mail."}),
        "genre": (None, {"genre_id": "Genre id.", "name": "Genre name, e.g. Rock."}),
        "invoice": (None, {
            "invoice_id": "Invoice id (one purchase).", "customer_id": "The customer who bought.", "invoice_date": "Purchase date.",
            "billing_address": "Billing street.", "billing_city": "Billing city.", "billing_state": "Billing state.",
            "billing_country": "Billing country: use for sales by country.", "billing_postal_code": "Billing postal code.",
            "total": "Invoice amount in USD (sum of its lines)."}),
        "invoice_line": (None, {
            "invoice_line_id": "Line id.", "invoice_id": "The invoice.", "track_id": "The track sold.",
            "unit_price": "Price paid per track in USD.", "quantity": "Copies bought (always 1)."}),
        "media_type": (None, {"media_type_id": "Media type id.", "name": "File format name."}),
        "playlist": (None, {"playlist_id": "Playlist id.", "name": "Playlist name; some names appear twice."}),
        "playlist_track": (None, {"playlist_id": "The playlist.", "track_id": "A track on it."}),
        "track": (None, {
            "track_id": "Track id.", "name": "Song title.", "album_id": "The album it is on.", "media_type_id": "File format.",
            "genre_id": "Genre.", "composer": "Song writer(s), not the performing artist; often NULL.",
            "milliseconds": "Duration in milliseconds (/ 60000 = minutes).", "bytes": "File size in bytes.",
            "unit_price": "List price in USD (0.99 or 1.99)."}),
    },
    "northwind": {
        "categories": (None, {
            "category_id": "Category id.", "category_name": "Category name.", "description": "What the category contains.",
            "picture": "Image (binary)."}),
        "customer_customer_demo": (None, {"customer_id": "The customer.", "customer_type_id": "Demographic type."}),
        "customer_demographics": (None, {"customer_type_id": "Type id.", "customer_desc": "Type description."}),
        "customers": (None, {
            "customer_id": "5-letter customer code.", "company_name": "Customer name (a company).", "contact_name": "Contact person.",
            "contact_title": "Contact's job title.", "address": "Street address.", "city": "City.", "region": "State or region; often NULL.",
            "postal_code": "Postal code.", "country": "Customer's country.", "phone": "Phone.", "fax": "Fax."}),
        "employee_territories": (None, {"employee_id": "The employee.", "territory_id": "A territory they cover."}),
        "employees": (None, {
            "employee_id": "Employee id.", "last_name": "Last name.", "first_name": _FULLNAME, "title": "Job title.",
            "title_of_courtesy": "Mr., Ms., Mrs. or Dr.", "birth_date": "Date of birth.", "hire_date": "Date hired.",
            "address": "Street address.", "city": "City.", "region": "State or region.", "postal_code": "Postal code.", "country": "Country.",
            "home_phone": "Home phone.", "extension": "Phone extension.", "photo": "Photo (binary).", "notes": "Biography.",
            "reports_to": "The manager's employee_id; NULL for the top manager.", "photo_path": "Photo link."}),
        "order_details": (None, {
            "order_id": "The order.", "product_id": "The product ordered.",
            "unit_price": "Price per unit charged on THIS order (can differ from products.unit_price).", "quantity": "Units ordered.",
            "discount": "Discount as a fraction: 0.25 = 25% off."}),
        "orders": (None, {
            "order_id": "Order id.", "customer_id": "The customer who ordered.", "employee_id": "The employee who handled the order.",
            "order_date": "Date ordered.", "required_date": "Date the customer needs it by; late = shipped_date > required_date.",
            "shipped_date": "Date shipped; NULL = not shipped yet.", "ship_via": "The shipping company (shippers.shipper_id).",
            "freight": "Shipping cost of the order; not part of sales.", "ship_name": "Recipient name.", "ship_address": "Delivery street.",
            "ship_city": "Delivery city.", "ship_region": "Delivery region.", "ship_postal_code": "Delivery postal code.",
            "ship_country": "Delivery country."}),
        "products": (None, {
            "product_id": "Product id.", "product_name": "Product name.", "supplier_id": "The supplier.", "category_id": "The category.",
            "quantity_per_unit": "Packaging as text, e.g. '24 - 12 oz bottles'.",
            "unit_price": "Current list price; for sales use order_details.unit_price.", "units_in_stock": "Units in stock now.",
            "units_on_order": "Units ordered from the supplier, not arrived yet.", "reorder_level": "Reorder when stock falls to this level.",
            "discontinued": "1 = no longer sold, 0 = still sold."}),
        "region": (None, {"region_id": "Region id.", "region_description": "Region name, e.g. Eastern."}),
        "shippers": (None, {"shipper_id": "Shipper id.", "company_name": "Shipping company name.", "phone": "Phone."}),
        "suppliers": (None, {
            "supplier_id": "Supplier id.", "company_name": "Supplier name.", "contact_name": "Contact person.",
            "contact_title": "Contact's job title.", "address": "Street address.", "city": "City.", "region": "Region; often NULL.",
            "postal_code": "Postal code.", "country": "Supplier's country.", "phone": "Phone.", "fax": "Fax.", "homepage": "Website."}),
        "territories": (None, {
            "territory_id": "Territory id.", "territory_description": "Territory name (a city).", "region_id": "Its region."}),
        "us_states": (None, {
            "state_id": "State id.", "state_name": "State name.", "state_abbr": "Two-letter code.", "state_region": "Part of the US, e.g. south."}),
    },
    "pagila": {
        "actor": (None, {"actor_id": "Actor id.", "first_name": _FULLNAME, "last_name": "Last name.", "last_update": _UPDATED}),
        "actor_info": ("Each actor with their films as one text; use film_actor to count films.", {
            "actor_id": "Actor id.", "first_name": "First name.", "last_name": "Last name.", "film_info": "Films by category."}),
        "address": (None, {
            "address_id": "Address id.", "address": "Street.", "address2": "Second line.", "district": "State or district.",
            "city_id": "The city.", "postal_code": "Postal code.", "phone": "Phone.", "last_update": _UPDATED}),
        "category": (None, {"category_id": "Category id.", "name": "Category name, e.g. Action.", "last_update": _UPDATED}),
        "city": (None, {"city_id": "City id.", "city": "City name.", "country_id": "Its country.", "last_update": _UPDATED}),
        "country": (None, {"country_id": "Country id.", "country": "Country name.", "last_update": _UPDATED}),
        "customer": (None, {
            "customer_id": "Customer id.", "store_id": "The customer's home store.", "first_name": _FULLNAME, "last_name": "Last name.",
            "email": "E-mail.", "address_id": "Home address (gives city and country).",
            "activebool": "Second active flag; differs from active for some customers.", "create_date": "Date the customer joined.",
            "last_update": _UPDATED, "active": "1 = active customer, 0 = inactive.", "uuid": "Technical id."}),
        "customer_list": ("Customers with address, city and country names in one row.", {
            "id": "The customer_id.", "name": "Full name.", "address": "Street.", "zip code": "Postal code.", "phone": "Phone.",
            "city": "City name.", "country": "Country name.", "notes": "'active' or empty.", "sid": "Home store id."}),
        "film": (None, {
            "film_id": "Film id.", "title": "Film title.", "description": "Plot summary.", "release_year": "Year released.",
            "language_id": "Spoken language.", "original_language_id": "Always NULL.", "rental_duration": "Days a rental may last (3-7).",
            "rental_rate": "Price of one rental in USD.", "length": "Running time in minutes.",
            "replacement_cost": "Cost in USD if the copy is lost.", "rating": "Age rating: G, PG, PG-13, R, NC-17 (not a review score).",
            "last_update": _UPDATED, "special_features": "Array of extras: Trailers, Commentaries, Deleted Scenes, Behind the Scenes.",
            "fulltext": "Search index (technical).", "length_hours": "Running time in hours."}),
        "film_actor": (None, {"actor_id": "An actor in the film.", "film_id": "The film.", "last_update": _UPDATED}),
        "film_category": (None, {"film_id": "The film.", "category_id": "Its category.", "last_update": _UPDATED}),
        "film_list": ("Films with category name and actors in one row.", {
            "fid": "The film_id.", "title": "Film title.", "description": "Plot summary.", "category": "Category name.",
            "price": "Rental price in USD.", "length": "Minutes.", "rating": "Age rating.", "actors": "Actor names, comma-separated."}),
        "inventory": (None, {
            "inventory_id": "One physical copy of a film.", "film_id": "The film.", "store_id": "The store that holds it.",
            "last_update": _UPDATED}),
        "language": (None, {"language_id": "Language id.", "name": "Language name.", "last_update": _UPDATED}),
        "nicer_but_slower_film_list": ("Same as film_list but slower; prefer film_list.", {
            "fid": "The film_id.", "title": "Film title.", "description": "Plot summary.", "category": "Category name.",
            "price": "Rental price in USD.", "length": "Minutes.", "rating": "Age rating.", "actors": "Actor names."}),
        "payment": (None, {
            "payment_id": "Payment id.", "customer_id": "The customer who paid.", "staff_id": "Staff member who took it.",
            "rental_id": "The rental paid for. Payments reach films and categories only through rental, then inventory.", "amount": "Amount paid in USD; SUM = revenue.", "payment_date": "When it was paid.",
            "uuid": "Technical id."}),
        "rental": (None, {
            "rental_id": "Rental id.", "rental_date": "When it was rented.", "inventory_id": "The copy rented (gives the film).",
            "customer_id": "The customer.", "return_date": "When it came back; NULL = still out.", "staff_id": "Staff member.",
            "last_update": _UPDATED, "uuid": "Technical id."}),
        "rental_by_category": ("Total payments per film category.", {"category": "Category name.", "total_sales": "Revenue in USD."}),
        "sales_by_film_category": ("Total payments per film category.", {"category": "Category name.", "total_sales": "Revenue in USD."}),
        "sales_by_store": ("Total payments per store.", {
            "store": "City,Country of the store.", "manager": "Manager's name.", "total_sales": "Revenue in USD."}),
        "staff": (None, {
            "staff_id": "Staff id.", "first_name": _FULLNAME, "last_name": "Last name.", "address_id": "Address.", "email": "E-mail.",
            "store_id": "The store they work at.", "active": "True if employed.", "username": "Login name.",
            "password": "Not for analysis.", "last_update": _UPDATED, "picture": "Photo (binary)."}),
        "staff_list": ("Staff with address, city and country names.", {
            "id": "The staff_id.", "name": "Full name.", "address": "Street.", "zip code": "Postal code.", "phone": "Phone.",
            "city": "City name.", "country": "Country name.", "sid": "Store id."}),
        "store": (None, {
            "store_id": "Store id.", "manager_staff_id": "The manager (staff.staff_id).", "address_id": "Store address.",
            "last_update": _UPDATED}),
    },
    "bird_formula_1": {
        "season_champions": (
            "One row per completed season: the driver who won that year's championship (world title). Use it for champions and titles. "
            "A driver's titles = number of rows; how many drivers won = COUNT(DISTINCT driver_id).", {
                "year": "Season won.", "driver_id": "The champion (drivers.driver_id).", "forename": "Champion's first name.",
                "surname": "Champion's last name.", "points": "Championship points at the end of that season.",
                "race_wins": "Races (Grands Prix) the champion won in that season."}),
        "season_constructor_champions": (
            "One row per completed season since 1958: the TEAM (constructor) that won that year's constructors' championship. "
            "A team's titles = number of rows; how many teams won = COUNT(DISTINCT constructor_id).", {
                "year": "Season won.", "constructor_id": "The team (constructors.constructor_id).", "name": "Team name.",
                "points": "Championship points at the end of that season.", "race_wins": "Races the team won in that season."}),
        "driver_standings": (
            "Drivers' championship table after EVERY race: many rows per driver per season. For titles use "
            "season_champions; for race wins use results (position = 1), don't count rows here.", {
                "race_id": "The race after which this table was taken.", "driver_id": "The driver.",
                "points": "Driver's total points so far this season, after this race (running total: never SUM it).",
                "position": "Place in the championship table after this race. 1 = leading at that moment, NOT a title and not a race win.",
                "position_text": "position as text.",
                "wins": "Races won so far this season (running total: never SUM or COUNT it)."}),
        "constructor_standings": (
            "Teams' championship table after EVERY race: many rows per team per season. For team titles use "
            "season_constructor_champions; for race wins use results (position = 1), don't count rows here.", {
                "race_id": "The race after which this table was taken.", "constructor_id": "The team.",
                "points": "Team's total points so far this season, after this race (running total: never SUM it).",
                "position": "Place in the teams' championship table after this race. 1 = leading at that moment, NOT a title.",
                "position_text": "position as text.",
                "wins": "Races the team won so far this season (running total: never SUM or COUNT it)."}),
        "constructor_results": ("Points each team scored in each race.", {
            "race_id": "The race.", "constructor_id": "The team.", "points": "Points the team scored in this race.",
            "status": "D = disqualified, else NULL."}),
        "results": ("One row per driver per race: the race result. Race wins (Grand Prix wins) = rows with position = 1.", {
            "race_id": "The race.", "driver_id": "The driver.", "constructor_id": "The team the driver drove for.", "number": "Car number.",
            "grid": "Starting place on the grid; 0 = no grid place.",
            "position": "Finishing place in this race; 1 = won the race. NULL = not classified (didn't finish).",
            "position_text": "position as text, or a letter code when not classified.",
            "position_order": "Final order including drivers who didn't finish.", "points": "Points the driver scored in this race.",
            "laps": "Number of laps completed.",
            "time": "Finish time as text: the winner's full time, the others' gap to the winner (+). NULL = no finish time.",
            "milliseconds": "Full race time in milliseconds.", "fastest_lap": "The lap number on which the driver was fastest.",
            "rank": "Rank of the driver's fastest lap in this race; 1 = fastest lap of the race."}),
        "races": ("Every Grand Prix, with its season and date.", {
            "year": "Season.", "round": "Number of the race within its season; the highest is the season's last race.",
            "circuit_id": "Where it was held.", "name": "Race name, e.g. Monaco Grand Prix.", "date": "Day the race was held.",
            "time": "Start time.", "url": "Web page of the race."}),
        "drivers": ("Drivers. Full name = forename + surname.", {
            "number": "Permanent car number; often NULL.", "forename": "First name.", "surname": "Last name.",
            "nationality": "Driver's nationality, e.g. British."}),
        "constructors": ("Teams (constructors), e.g. Ferrari.", {"name": "Team name.", "nationality": "Team's nationality."}),
        "circuits": ("Race tracks.", {
            "circuit_ref": "Short name of the circuit.", "name": "Full name of the circuit.", "location": "City.",
            "country": "Country of the circuit.", "alt": "Always NULL.", "url": "Web page."}),
        "seasons": ("List of seasons (years).", {"year": "Season.", "url": "Web page of the season."}),
        "status": ("How a driver's race ended.", {"status": "Reason, e.g. Finished, Disqualified, Accident."}),
        "lap_times": ("One row per driver per lap.", {
            "position": "Place in the race at the end of this lap.", "time": "Lap time as text (m:ss.sss).",
            "milliseconds": "Lap time in milliseconds: use for averages and fastest laps."}),
        "pit_stops": ("One row per pit stop.", {
            "stop": "Which stop of this driver in this race (1 = first).", "lap": "Lap on which the driver stopped.", "time": "Time of day.",
            "duration": "Length of the stop in seconds, as text.", "milliseconds": "Length of the stop in milliseconds."}),
        "qualifying": ("Qualifying result of each driver before a race.", {
            "qualify_id": "Row id.", "constructor_id": "The team.", "number": "Car number.", "position": "Qualifying place; 1 = pole position."}),
    },
    "bird_california_schools": {
        "frpm": ("Free and reduced-price school meals per school, with enrollment.", {
            "cdscode": "14-digit school id; joins schools.cdscode.", "county_name": "County name.",
            "irc": "1 = independently reporting charter school.", "enrollment_k_12": "Number of students, kindergarten to grade 12.",
            "percent_eligible_free_k_12": "Share eligible for free meals as a fraction 0-1.",
            "percent_eligible_frpm_k_12": "Share eligible for free or reduced-price meals as a fraction 0-1.",
            "enrollment_ages_5_17": "Number of students aged 5 to 17.",
            "percent_eligible_free_ages_5_17": "Share aged 5-17 eligible for free meals, fraction 0-1.",
            "frpm_count_ages_5_17": "Students aged 5-17 eligible for free or reduced-price meals.",
            "percent_eligible_frpm_ages_5_17": "Share aged 5-17 eligible for free or reduced-price meals, fraction 0-1.",
            "low_grade": "Lowest grade taught.", "high_grade": "Highest grade taught."}),
        "satscores": ("SAT results: one row per school (rtype S) and one per district (rtype D).", {
            "cds": "14-digit id of the school or district; joins schools.cdscode.",
            "rtype": "S = a school, D = a whole district (don't add both).", "sname": "School name; NULL on district rows.",
            "dname": "District name.", "enroll12": "Number of students in grade 12.", "num_tst_takr": "Number of students who took the SAT.",
            "avg_scr_read": "Average SAT reading score.", "avg_scr_math": "Average SAT math score.",
            "avg_scr_write": "Average SAT writing score.", "num_ge1500": "Number of test takers with a total score of 1500 or more."}),
        "schools": ("California schools and districts: location, type, status, administrators.", {
            "cdscode": "14-digit school id (county + district + school).", "ncesdist": "National id of the district.",
            "ncesschool": "National id of the school within its district.", "status_type": "Active, Closed, Merged or Pending.",
            "district": "District name.", "school": "School name; NULL on district rows.",
            "doc": "District type code, e.g. 52 = Elementary School District, 54 = Unified School District; text in doctype.",
            "doctype": "District type as text.", "soc": "School type code; text in soctype.", "soctype": "School type as text.",
            "ed_ops_code": "Education option code; text in ed_ops_name.",
            "eilcode": "School level code: ELEM, INTMIDJR, HS, ELEMHIGH, PS, A, UG; text in eilname.",
            "gsoffered": "Grades offered, e.g. 9-12.", "gsserved": "Grades that actually have students.",
            "virtual": "F = fully virtual, P = partly virtual, N = not virtual.", "magnet": "1 = magnet school, 0 = not.",
            "charter": "1 = charter school, 0 = not.", "adm_lname2": "Second administrator's last name.",
            "adm_email2": "Second administrator's e-mail.", "adm_fname2": "Second administrator's first name.",
            "adm_fname3": "Third administrator's first name.", "adm_lname3": "Third administrator's last name.",
            "adm_email3": "Third administrator's e-mail."}),
    },
    "bird_debit_card_specializing": {
        "customers": ("Petrol-station card customers.", {
            "segment": "Customer segment: SME, LAM or KAM.", "currency": "Currency the customer pays in: CZK or EUR."}),
        "gasstations": ("Petrol stations.", {
            "country": "CZE = Czech Republic, SVK = Slovakia.", "segment": "Station type: Premium, Discount, Value for money, Noname, Other."}),
        "products": ("Fuels and goods sold.", {"description": "Product name, in Czech."}),
        "transactions_1k": ("A sample of 1,000 card purchases.", {
            "amount": "Quantity bought (e.g. litres of fuel).",
            "price": "TOTAL price of the purchase, not per unit (28 units = 672.64). Price per unit = price / amount."}),
        "yearmonth": ("Consumption of each customer per month.", {
            "date": "Month as a number YYYYMM, e.g. 201207 = July 2012 (201112 to 201311).",
            "consumption": "The customer's consumption in that month."}),
    },
    "bird_financial": {
        "account": ("Bank accounts.", {
            "district_id": "District of the branch.", "date": "Date the account was opened.",
            "frequency": "How often statements are issued: POPLATEK MESICNE = monthly, POPLATEK TYDNE = weekly, "
                         "POPLATEK PO OBRATU = after each transaction."}),
        "card": ("Cards issued to clients.", {
            "disp_id": "The client-account link it belongs to (disp).", "issued": "Date the card was issued."}),
        "client": ("Bank clients.", {
            "client_id": "Client id.", "birth_date": "Date of birth.", "district_id": "District where the client lives."}),
        "disp": ("Which client may use which account.", {"type": "OWNER = owns the account, DISPONENT = may only use it."}),
        "district": ("Districts with population and economic figures.", {
            "district_id": "District id.", "a2": "District name.", "a3": "Region name.", "a4": "Number of inhabitants.",
            "a5": "Number of municipalities with fewer than 500 inhabitants.", "a6": "Number of municipalities with 500-1999 inhabitants.",
            "a7": "Number of municipalities with 2000-9999 inhabitants.", "a8": "Number of municipalities with 10000 or more inhabitants.",
            "a9": "Number of cities.", "a10": "Share of urban inhabitants in percent.", "a11": "Average salary.",
            "a12": "Unemployment rate in 1995, percent.", "a13": "Unemployment rate in 1996, percent.",
            "a14": "Entrepreneurs per 1000 inhabitants.", "a15": "Number of crimes committed in 1995.",
            "a16": "Number of crimes committed in 1996."}),
        "loan": ("Loans.", {
            "duration": "Loan length in months (12-60).", "payments": "Amount paid each month (amount / duration).", "amount": "Amount lent."}),
        "trans": ("Account transactions.", {
            "account_id": "The account.", "account": "The other party's account number; often NULL.",
            "type": "PRIJEM = money in; VYDAJ (and VYBER, cash) = money out."}),
    },
    "bird_student_club": {
        "expense": ("Money the club spent.", {"expense_id": "Expense id."}),
        "income": ("Money the club received.", {}), "member": ("Club members.", {}), "event": ("Club events.", {}),
        "attendance": ("Which member attended which event.", {}), "budget": ("Budget lines of events.", {}),
        "major": ("Study majors.", {}), "zip_code": ("US ZIP codes with city, county and state.", {}),
    },
    "bird_superhero": {
        "superhero": ("Superheroes; *_id columns lead to the names in the other tables.", {}),
        "colour": ("Colours, used for eyes, hair and skin.", {}), "gender": ("Genders.", {}), "race": ("Races (species), e.g. Human.", {}),
        "publisher": ("Comic publishers.", {}), "superpower": ("Powers.", {}), "alignment": ("Good, Bad, Neutral.", {}),
        "attribute": ("Attributes such as Strength or Speed.", {}), "hero_attribute": ("Each hero's score for each attribute.", {}),
        "hero_power": ("Which hero has which power.", {}),
    },
    "bird_thrombosis_prediction": {
        "patient": ("Patients.", {"description": "Date the patient's data was first recorded.", "birthday": "Date of birth."}),
        "laboratory": ("Laboratory tests: one row per patient per test date.", {
            "date": "Date of the laboratory tests.", "ua": "Uric acid. Normal: below 8.0 (male), below 6.5 (female).",
            "pic": "Plasmin inhibitor complex (blood clotting marker).", "tat": "Thrombin-antithrombin complex (blood clotting marker).",
            "tat2": "Thrombin-antithrombin complex, second measurement."}),
        "examination": ("Special examinations for thrombosis.", {}),
    },
    "bird_toxicology": {
        "molecule": ("Molecules and whether they cause cancer.", {
            "molecule_id": "Molecule id, e.g. TR000.", "label": "'+' = carcinogenic, '-' = not carcinogenic."}),
        "atom": ("Atoms of each molecule.", {}), "bond": ("Bonds of each molecule.", {}),
        "connected": ("Which atoms each bond connects; every bond is listed twice, once per direction.", {}),
    },
}


def merged(old: str | None, text: str) -> str:
    """The new text, keeping the loader's "Original name: X." (users and BIRD's questions use those names)."""
    m = re.match(r"Original name: .*?\.(?=\s|$)", old or "")
    return f"{m.group(0)} {text}" if m else text


def _columns(conn: psycopg.Connection, schema: str) -> dict[tuple[str, str], tuple[str, str | None]]:
    """(table, column) -> (relkind, comment); partitions are left out because their parent carries the meaning."""
    return {(t, c): (kind, old) for t, c, kind, old in conn.execute(
        "SELECT c.relname, a.attname, c.relkind::text, col_description(c.oid, a.attnum) FROM pg_class c "
        "JOIN pg_namespace n ON n.oid = c.relnamespace JOIN pg_attribute a ON a.attrelid = c.oid "
        "WHERE n.nspname = %s AND a.attnum > 0 AND NOT a.attisdropped AND c.relkind IN ('r', 'v', 'm', 'p') AND NOT c.relispartition "
        "ORDER BY 1, a.attnum", (schema,))}


def apply(conn: psycopg.Connection, schema: str) -> tuple[int, list[str]]:
    """Create the schema's views and write its comments. Returns (comments written, names that don't exist)."""
    if not _columns(conn, schema):
        return 0, []
    sid = sql.Identifier(schema)
    for (s, name), query in VIEWS.items():
        if s == schema:
            view = sql.SQL("{}.{}").format(sid, sql.Identifier(name))
            conn.execute(sql.SQL("CREATE OR REPLACE VIEW {} AS {}").format(view, sql.SQL(query)))  # type: ignore[arg-type]
            conn.execute(sql.SQL("GRANT SELECT ON {} TO {}").format(view, sql.Identifier(RO_ROLE)))
    cols = _columns(conn, schema)
    kinds = {t: kind for (t, _), (kind, _) in cols.items()}
    done, missing = 0, []
    for table, (text, columns) in D[schema].items():
        if table not in kinds:
            missing.append(table)
            continue
        rel = sql.SQL("{}.{}").format(sid, sql.Identifier(table))
        if text:
            kind = sql.SQL({"v": "VIEW", "m": "MATERIALIZED VIEW"}.get(kinds[table], "TABLE"))  # type: ignore[arg-type]
            conn.execute(sql.SQL("COMMENT ON {} {} IS {}").format(kind, rel, sql.Literal(text)))
            done += 1
        for col, meaning in columns.items():
            if (table, col) not in cols:
                missing.append(f"{table}.{col}")
                continue
            conn.execute(sql.SQL("COMMENT ON COLUMN {}.{} IS {}").format(
                rel, sql.Identifier(col), sql.Literal(merged(cols[table, col][1], meaning))))
            done += 1
    return done, missing


def undescribed(conn: psycopg.Connection, schema: str) -> list[str]:
    return [f"{t}.{c}" for (t, c), (_, text) in _columns(conn, schema).items() if not text]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="only list the columns without a description")
    a = ap.parse_args()
    with psycopg.connect(os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")) as conn:
        for schema in D:
            done, missing = (0, []) if a.check else apply(conn, schema)
            left = undescribed(conn, schema)
            print(f"{schema}: {done} descriptions" + (f"; NOT FOUND: {', '.join(missing)}" if missing else "")
                  + (f"; still undescribed: {', '.join(left)}" if left else ""))


if __name__ == "__main__":
    main()
