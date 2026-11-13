"""Tests af Flask-API'et (web/app.py). Databasen erstattes af falske data, så ingen PostgreSQL er nødvendig."""
import pytest

import app as webapp

RAEKKER = [
    {"hospital": "Riget", "lokale": "A1", "indhold": 80, "lav": False},
    {"hospital": "Riget", "lokale": "B2", "indhold": 10, "lav": True},
]


@pytest.fixture
def client(monkeypatch):
    """Opsætning, der kører før hver test: kendt API-nøgle og falske databasesvar."""
    monkeypatch.setattr(webapp, "API_KEY", "testnoegle")
    monkeypatch.setattr(webapp.db, "latest_levels", lambda: RAEKKER)
    monkeypatch.setattr(webapp.db, "level_history", lambda beholder_id: [{"id": beholder_id}])
    return webapp.app.test_client()


def test_status_uden_noegle_giver_401(client):
    assert client.get("/api/status").status_code == 401


def test_status_med_forkert_noegle_giver_401(client):
    r = client.get("/api/status", headers={"X-API-Key": "forkert"})
    assert r.status_code == 401


def test_status_med_rigtig_noegle_giver_data(client):
    r = client.get("/api/status", headers={"X-API-Key": "testnoegle"})
    assert r.status_code == 200
    assert r.get_json()[0]["indhold"] == 80


def test_historik_kraever_noegle(client):
    assert client.get("/api/historik/1").status_code == 401
    r = client.get("/api/historik/1", headers={"X-API-Key": "testnoegle"})
    assert r.get_json() == [{"id": 1}]


def test_uden_konfigureret_noegle_afvises_alt(monkeypatch, client):
    monkeypatch.setattr(webapp, "API_KEY", "")
    r = client.get("/api/status", headers={"X-API-Key": ""})
    assert r.status_code == 401


def test_soejlediagram_er_roed_ved_lavt_niveau():
    fig = webapp.build_figure(RAEKKER)
    farver = list(fig.data[0].marker.color)
    assert farver == ["#30a46c", "#e5484d"]   # grøn, rød