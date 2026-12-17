"""V2-976 (2026-12-17): «Llévame a la Torre Eiffel» routed to a street called «Torre Eiffel» in another country —
Photon's first hit for a bare name is not the prominent place, Nominatim's is. The geocoder that ranks by
prominence leads, and each geocoder's declared interval is kept without waiting: a burst falls to the next one."""
import pytest

from widgets.map import data as mp, travel

_PARIS = (48.8584, 2.2945)
_ELSEWHERE = (21.88, -102.29)


@pytest.fixture
def services(monkeypatch):
    """Nominatim answers the prominent place, Photon a homonym elsewhere; every call is recorded."""
    monkeypatch.setattr(travel, "_LAST_CALL", {})
    clock = [100.0]
    monkeypatch.setattr(travel, "monotonic", lambda: clock[0])
    seen = []

    def get(url, timeout=None):
        seen.append("nominatim" if "nominatim" in url else "photon" if "photon" in url else "other")
        if "nominatim" in url:
            return [{"lat": str(_PARIS[0]), "lon": str(_PARIS[1]), "display_name": "Tour Eiffel, Paris"}]
        if "photon" in url:
            return {"features": [{"geometry": {"coordinates": [_ELSEWHERE[1], _ELSEWHERE[0]]}, "properties": {}}]}
        return {"results": []}
    monkeypatch.setattr(mp, "_get", get)
    return seen, clock


@pytest.mark.parametrize("name", ["Torre Eiffel", "Eiffel Tower", "Sagrada Família"])
def test_a_bare_name_resolves_through_the_ranked_geocoder(services, name):
    seen, _ = services
    hit = mp._geocode(name)
    assert (hit["lat"], hit["lon"]) == _PARIS and seen == ["nominatim"]


def test_navigate_takes_the_prominent_place(services, monkeypatch):
    monkeypatch.setattr(mp, "_load", lambda: {**mp._seed(), "mode": "driving", "origin": None, "saved": []})
    monkeypatch.setattr(mp.store, "save", lambda *a, **k: None)
    got = mp.apply_action("navigate", {"destination": "Torre Eiffel"})
    assert got["ok"], got
    assert "48.858400" in got["links"]["google"], got


def test_a_burst_keeps_the_interval_without_waiting(services):
    seen, clock = services
    for name in ("A", "B", "C", "D", "E", "F"):
        assert mp._geocode(name)
    assert seen.count("nominatim") == 1 and seen.count("photon") == 5, seen
    clock[0] += 1.0
    seen.clear()
    mp._geocode("G")
    assert seen == ["nominatim"], "its interval passed: the ranked geocoder leads again"


def test_an_interval_is_read_from_its_declaration(monkeypatch):
    monkeypatch.setattr(travel, "_LAST_CALL", {})
    monkeypatch.setattr(travel, "monotonic", lambda: 50.0)
    assert travel.take_turn("any", 2.0) and not travel.take_turn("any", 2.0)
    assert travel.take_turn("free", 0.0) and travel.take_turn("free", 0.0)
    assert all(len(row) == 3 and row[2] >= 0 for row in travel.GEOCODERS)
