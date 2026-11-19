"""Tests af Flask-API'et (web/app.py). Databasen erstattes af falske data, så ingen PostgreSQL er nødvendig."""
import pytest

import app as webapp

RAEKKER = [
    {"hospital": "Riget", "lokale": "A1", "indhold": 80, "lav": False},
    {"hospital": "Riget", "lokale": "B2", "indhold": 10, "lav": True},
]
BEARER = {"Authorization": "Bearer testnoegle"}

DAGE = [
    {"dag": "2026-11-17", "antal": 3, "godkendte": 2, "andel": 66.7},
    {"dag": "2026-11-18", "antal": 2, "godkendte": 1, "andel": 50.0},
]


@pytest.fixture
def client(monkeypatch):
    """Opsætning, der kører før hver test: kendt API-nøgle og falske databasesvar."""
    monkeypatch.setattr(webapp, "API_KEY", "testnoegle")
    monkeypatch.setattr(webapp.db, "latest_levels", lambda: RAEKKER)
    monkeypatch.setattr(webapp.db, "level_history", lambda beholder_id: [{"id": beholder_id}])
    monkeypatch.setattr(webapp.db, "godkendelse_pr_dag", lambda beholder_id=None: DAGE)
    monkeypatch.setattr(webapp.db, "travle_dage", lambda min_antal, beholder_id=None: [{"min": min_antal, "id": beholder_id}])
    return webapp.app.test_client()


def test_status_uden_noegle_giver_401(client):
    assert client.get("/api/status").status_code == 401


def test_status_med_forkert_noegle_giver_401(client):
    r = client.get("/api/status", headers={"Authorization": "Bearer forkert"})
    assert r.status_code == 401


def test_status_med_rigtig_noegle_giver_data(client):
    r = client.get("/api/status", headers=BEARER)
    assert r.status_code == 200
    assert r.get_json()[0]["indhold"] == 80


def test_historik_kraever_noegle(client):
    assert client.get("/api/historik/1").status_code == 401
    r = client.get("/api/historik/1", headers=BEARER)
    assert r.get_json() == [{"id": 1}]


def test_uden_konfigureret_noegle_afvises_alt(monkeypatch, client):
    monkeypatch.setattr(webapp, "API_KEY", "")
    r = client.get("/api/status", headers={"Authorization": "Bearer "})
    assert r.status_code == 401


def test_soejlediagram_er_roed_ved_lavt_niveau():
    fig = webapp.build_figure(RAEKKER)
    farver = list(fig.data[0].marker.color)
    assert farver == ["#30a46c", "#e5484d"]   # grøn, rød


def test_statistik_kraever_noegle(client):
    assert client.get("/api/statistik/1").status_code == 401
    r = client.get("/api/statistik/1", headers=BEARER)
    assert r.status_code == 200
    assert r.get_json()[0]["andel"] == 66.7


def test_travle_dage_bruger_min_fra_url(client):
    r = client.get("/api/travle-dage/1?min=3", headers=BEARER)
    assert r.get_json() == [{"min": 3, "id": 1}]
    r = client.get("/api/travle-dage/1", headers=BEARER)
    assert r.get_json() == [{"min": 5, "id": 1}]      # standard


def test_travle_dage_afviser_ugyldig_min(client):
    r = client.get("/api/travle-dage/1?min=0", headers=BEARER)
    assert r.status_code == 400


def test_statistikdiagram_har_to_serier_og_rigtige_tal():
    fig = webapp.build_stat_figure(DAGE)
    assert [s.name for s in fig.data] == ["Godkendt", "Ikke godkendt"]
    assert list(fig.data[0].y) == [2, 1]      # godkendte
    assert list(fig.data[1].y) == [1, 1]      # antal minus godkendte


def test_forsiden_viser_besked_uden_statistik(client, monkeypatch):
    monkeypatch.setattr(webapp.db, "godkendelse_pr_dag", lambda beholder_id=None: [])
    html = client.get("/").get_data(as_text=True)
    assert "Ingen gennemførte gnidninger endnu" in html


def test_gammel_x_api_key_header_virker_ikke_laengere(client):
    assert client.get("/api/status", headers={"X-API-Key": "testnoegle"}).status_code == 401


def test_andet_skema_end_bearer_afvises(client):
    assert client.get("/api/status", headers={"Authorization": "Basic testnoegle"}).status_code == 401


def test_egen_beholder_er_sort_under_graensen(monkeypatch):
    monkeypatch.setattr(webapp.db, "BEHOLDER_ID", 1)
    raekker = [{"hospital": "A", "lokale": "1", "indhold": 5, "lav": True, "beholder_id": 1},
               {"hospital": "B", "lokale": "2", "indhold": 5, "lav": True, "beholder_id": 2}]
    assert list(webapp.build_figure(raekker).data[0].marker.color) == ["#000000", "#e5484d"]
