"""Tests af db.py's statistikfunktioner. psycopg2 erstattes af en falsk forbindelse, så ingen PostgreSQL er nødvendig.
Selve SQL'en (GROUP BY, HAVING og den gemte procedure) er kørt mod en rigtig PostgreSQL med kendte data."""
import datetime
from decimal import Decimal

import pytest

import db


class FalskForbindelse:
    """Ligner en psycopg2-forbindelse: husker SQL og parametre og svarer med de rækker, testen giver."""
    def __init__(self, raekker):
        self.raekker, self.sql, self.params = raekker, None, None

    def close(self): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def cursor(self): return self
    def execute(self, sql, params=None): self.sql, self.params = sql, params
    def fetchall(self): return self.raekker


@pytest.fixture
def falsk(monkeypatch):
    """Giver en funktion, der får db._conn til at returnere en falsk forbindelse med de ønskede rækker."""
    def saet(raekker):
        forb = FalskForbindelse(raekker)
        monkeypatch.setattr(db, "_conn", lambda dbname: forb)
        return forb
    return saet


def test_sessions_per_dag_bruger_group_by_og_laver_dicts(falsk):
    forb = falsk([(datetime.date(2026, 11, 17), 3, 2, Decimal("4.9"))])
    assert db.sessions_per_dag(1) == [dict(dag="2026-11-17", antal=3, godkendte=2, gns_sek=4.9)]
    assert "GROUP BY" in forb.sql and forb.params == (1,)


def test_sessions_per_dag_bruger_standardbeholder(falsk):
    forb = falsk([])
    db.sessions_per_dag()
    assert forb.params == (db.BEHOLDER_ID,)


def test_travle_dage_bruger_having_og_graense(falsk):
    forb = falsk([(datetime.date(2026, 11, 17), 3, 2)])
    assert db.travle_dage("3", beholder_id=1) == [dict(dag="2026-11-17", antal=3, godkendte=2)]
    assert "HAVING" in forb.sql and forb.params == (1, 3)     # min_antal bliver til et heltal


def test_godkendelse_pr_dag_kalder_den_gemte_procedure(falsk):
    forb = falsk([(datetime.date(2026, 11, 18), 2, 1, Decimal("50.0"))])
    assert db.godkendelse_pr_dag(1) == [dict(dag="2026-11-18", antal=2, godkendte=1, andel=50.0)]
    assert "godkendelse_pr_dag(%s)" in forb.sql and forb.params == (1,)


@pytest.mark.parametrize("indgang, forventet", [
    (42, 42), ("42", 42), ("42.5", 42), (" 7 ", 7), (100, 100), (0, 0),
    ("abc", None), ("-5", None), ("101", None), ("", None), (None, None), ("12; DROP TABLE x", None),
])
def test_parse_pct(indgang, forventet):
    """Regex-tjekket accepterer kun tal 0-100 og afviser alt andet."""
    assert db.parse_pct(indgang) == forventet
