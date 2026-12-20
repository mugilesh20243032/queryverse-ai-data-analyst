"""datasets/describe.py: column meanings and the champion views."""
from __future__ import annotations

import psycopg
import pytest
from describe import VIEWS, D, apply, merged, undescribed

from .conftest import APP_DB, RO_DB

DDL = """
DROP SCHEMA IF EXISTS bird_formula_1 CASCADE; CREATE SCHEMA bird_formula_1; GRANT USAGE ON SCHEMA bird_formula_1 TO analyst_ro;
CREATE TABLE bird_formula_1.races (race_id int, year int, round int);
CREATE TABLE bird_formula_1.drivers (driver_id int, forename text, surname text);
CREATE TABLE bird_formula_1.constructors (constructor_id int, name text);
CREATE TABLE bird_formula_1.driver_standings (race_id int, driver_id int, points int, position int, wins int);
CREATE TABLE bird_formula_1.constructor_standings (race_id int, constructor_id int, points int, position int, wins int);
COMMENT ON COLUMN bird_formula_1.driver_standings.position IS 'Original name: position. position or track of circuits';
INSERT INTO bird_formula_1.races VALUES (1, 2000, 1), (2, 2000, 2), (3, 2001, 1), (4, 2001, 2);
INSERT INTO bird_formula_1.drivers VALUES (1, 'Ada', 'Early'), (2, 'Bo', 'Late');
INSERT INTO bird_formula_1.constructors VALUES (9, 'Reds');
-- Ada leads after the first race, Bo wins the title; 2001 isn't finished (no table after its last race)
INSERT INTO bird_formula_1.driver_standings VALUES (1, 1, 10, 1, 1), (1, 2, 6, 2, 0), (2, 1, 12, 2, 1), (2, 2, 16, 1, 1), (3, 1, 10, 1, 1);
INSERT INTO bird_formula_1.constructor_standings VALUES (1, 9, 16, 1, 1), (2, 9, 28, 1, 2);
"""


@pytest.fixture
def f1():
    with psycopg.connect(APP_DB.replace("postgresql+psycopg://", "postgresql://"), autocommit=True) as c:
        c.execute(DDL)
        yield c
        c.execute("DROP SCHEMA bird_formula_1 CASCADE")


def test_champions_are_leaders_after_the_last_race_of_a_finished_season(f1):
    for _ in range(2):                                          # idempotent: it runs on every start
        done, missing = apply(f1, "bird_formula_1")
    assert done and "driver_standings.position" not in missing and "results" in missing      # an absent table is reported, not fatal
    with psycopg.connect(RO_DB) as ro:                          # the agent's read-only role can use the views
        assert ro.execute("SELECT year, surname, race_wins FROM bird_formula_1.season_champions").fetchall() == [(2000, "Late", 1)]
        assert ro.execute("SELECT year, name FROM bird_formula_1.season_constructor_champions").fetchall() == [(2000, "Reds")]
    text = f1.execute("SELECT col_description('bird_formula_1.driver_standings'::regclass, 4)").fetchone()[0]
    assert text.startswith("Original name: position. Place in the championship table") and "circuits" not in text
    assert not [c for c in undescribed(f1, "bird_formula_1") if c.startswith("season_")]


def test_a_dataset_that_is_not_loaded_is_skipped(f1):
    assert apply(f1, "chinook") == (0, [])


def test_texts_are_complete_and_short():
    assert merged(None, "X.") == "X." and merged("Original name: Enrollment (K-12). old", "New.") == "Original name: Enrollment (K-12). New."
    assert {t for _, t in VIEWS} <= set(D["bird_formula_1"])
    for schema, tables in D.items():
        for table, (text, cols) in tables.items():
            assert text is None or len(text) <= 260, (schema, table)
            assert all(t.endswith((".", ")")) and len(t) <= 160 for t in cols.values()), (schema, table)
