"""Tests af klient.py: requests erstattes af en falsk, så ingen server er nødvendig."""
import klient


class FalskSvar:
    def __init__(self, data, status=200):
        self.data, self.status = data, status

    def raise_for_status(self):
        if self.status >= 400:
            raise RuntimeError(f"HTTP {self.status}")

    def json(self):
        return self.data


def test_hent_sender_bearer_token_og_bruger_ca(monkeypatch):
    set_ = {}

    def falsk_get(url, headers, verify, timeout):
        set_.update(url=url, headers=headers, verify=verify)
        return FalskSvar([{"ok": True}])

    monkeypatch.setattr(klient, "TOKEN", "hemmelig")
    monkeypatch.setattr(klient, "URL", "https://server:8000")
    monkeypatch.setattr(klient.requests, "get", falsk_get)
    assert klient.hent("/api/status") == [{"ok": True}]
    assert set_["url"] == "https://server:8000/api/status"
    assert set_["headers"] == {"Authorization": "Bearer hemmelig"}
    assert set_["verify"] == klient.CA


def test_hent_giver_fejl_ved_401(monkeypatch):
    monkeypatch.setattr(klient.requests, "get", lambda *a, **k: FalskSvar([], status=401))
    try:
        klient.hent("/api/status")
    except RuntimeError as e:
        assert "401" in str(e)
    else:
        raise AssertionError("burde have givet fejl")
