"""Map handoffs carry a mode and public coordinates alone. Probes reuse the live provider adapters."""

from urllib.parse import parse_qs, urlsplit

import pytest

from widgets.map import travel


DEST = {"name": "Private destination", "lat": 49, "lon": -2}
START = {"name": "Private origin", "lat": 48, "lon": -1}


@pytest.mark.parametrize("mode,apple,osm", [
    ("driving", "driving", "car"), ("walking", "walking", "foot"),
    ("bicycling", "cycling", "bike"), ("transit", "transit", None),
])
@pytest.mark.parametrize("start", [None, START])
def test_handoffs_use_only_the_requested_mode_and_origin(mode, apple, osm, start):
    plan = travel.plan(DEST, mode, start)
    assert plan["mode"] == mode and plan["origin"] == start
    assert "duration" not in plan and "steps" not in plan
    links = plan["links"]
    assert all(url.startswith("https://") and "Private" not in url for url in links.values())
    google, maps = (urlsplit(links[k]) for k in ("google", "apple"))
    assert google.netloc == "www.google.com" and maps.netloc == "maps.apple.com"
    g, a = parse_qs(google.query), parse_qs(maps.query)
    assert g["travelmode"] == [mode] and a["mode"] == [apple]
    assert g["dir_action"] == ["navigate"]
    assert g["destination"] == a["destination"] == ["49.000000,-2.000000"]
    assert g.get("origin") == a.get("source") == (["48.000000,-1.000000"] if start else None)
    if start and osm:
        link = urlsplit(links["osm"])
        assert link.netloc == "www.openstreetmap.org"
        assert parse_qs(link.query) == {"engine": ["fossgis_osrm_" + osm],
                                        "route": ["48.000000,-1.000000;49.000000,-2.000000"]}
    else:
        assert "osm" not in links


def test_invalid_handoffs_cannot_default_to_a_car_or_another_location():
    with pytest.raises(ValueError):
        travel.plan(DEST, "other")
    with pytest.raises(ValueError):
        travel.plan(DEST, "walking", {**START, "lon": float("inf")})


def test_each_check_is_independent_and_uses_a_bounded_public_probe():
    def get(url, timeout):
        assert 0 < timeout <= 1.5
        if "photon." in url:
            raise TimeoutError("private diagnostic")
        if "nominatim." in url:
            return []
        if "open-meteo." in url:
            return {"results": [{"name": "City", "latitude": 51, "longitude": 1}]}
        assert "project-osrm.org/route/v1/driving/" in url
        path = urlsplit(url).path.rsplit("/", 1)[1]
        points = [list(map(float, pair.split(","))) for pair in path.split(";")]
        steps = [{"maneuver": {"type": "depart"}, "geometry": {"coordinates": points}},
                 {"maneuver": {"type": "arrive"}, "geometry": {"coordinates": points[-1:]}}]
        return {"routes": [{"distance": 1, "duration": 2, "legs": [{"steps": steps}]}]}

    rows = travel.check_providers(get)
    assert {row["provider"]: row["status"] for row in rows} == {
        "photon": "fail", "nominatim": "empty", "openmeteo": "ok", "osrm": "ok"}
    assert all(row["ms"] >= 0 for row in rows) and "private diagnostic" not in str(rows)


def test_city_fallback_encodes_the_query_and_rejects_an_invalid_position():
    def get(url, timeout):
        assert parse_qs(urlsplit(url).query)["name"] == ["A & B"]
        return {"results": [{"latitude": 91, "longitude": 15, "name": "Wrong"}]}

    with pytest.raises(ValueError):
        travel.city("A & B", 1, get)


@pytest.mark.parametrize("provider", ["google", "apple", "osm"])
def test_a_shared_route_returns_to_its_destination_not_its_origin(provider):
    url = travel.plan(DEST, "walking", START)["links"][provider]
    pin = travel.navigation.destination(url, None, None, None)
    assert (pin["lat"], pin["lon"]) == (DEST["lat"], DEST["lon"])


def test_an_apple_place_uses_the_pin_instead_of_the_viewport():
    pin = travel.navigation.destination("https://maps.apple.com/place?coordinate=49%2C-2&center=48,-1", None, None, None)
    assert (pin["lat"], pin["lon"]) == (49, -2)
    with pytest.raises(ValueError):
        travel.navigation.destination("https://maps.apple.com/frame?center=49,-2", None, None, None)


def test_a_city_can_be_resolved_after_two_misses(monkeypatch):
    from widgets.map import data

    def get(url, timeout):
        if "photon." in url:
            return {"features": []}
        if "nominatim." in url:
            return []
        assert urlsplit(url).netloc == "geocoding-api.open-meteo.com"
        return {"results": [{"name": "City", "latitude": 51, "longitude": 1}]}

    monkeypatch.setattr(data, "_get", get)
    assert data._geocode("City") == {"lat": 51, "lon": 1, "found": "City"}


def _directions(road_end, marker):
    def get(url, timeout):
        lines = [("depart", [[4, 51.02], road_end]), ("arrive", [marker])]
        steps = [{"maneuver": {"type": turn}, "geometry": {"coordinates": points}} for turn, points in lines]
        return {"routes": [{"distance": 900, "duration": 120, "legs": [{"steps": steps}]}]}

    return travel.navigation.directions({"lat": 51.02, "lon": 4}, {"lat": 51, "lon": 4}, get, "osrm")


@pytest.mark.parametrize("road_end,marker", [
    ([4, 51.01], [4, 51]),       # a marker on the pin cannot extend the actual road
    ([4, 51], [4.02, 51]),       # nor may the arrival marker end elsewhere
    ([4, 51], [4, 51, 0]),       # a malformed arrival never certifies a route
    ([4, 51.02], [4, 51.02]),    # no usable driving segment
])
def test_the_arrival_marker_must_agree_with_the_road(road_end, marker):
    with pytest.raises(ValueError):
        _directions(road_end, marker)


@pytest.mark.parametrize("latitude,gap", [(51.01, 1112), (51.0005, 56), (51.00018, 21), (51.00017, None)])
def test_a_route_reports_the_remaining_gap_from_the_road_to_the_pin(latitude, gap):
    result = _directions([4, latitude], [4, latitude + 0.00001])
    assert result["ok"] and result.get("road_end_gap_m") == gap
    assert result["distance"] == 900 and result["duration"] == 120


def test_a_nearby_road_across_the_date_line_can_reach_the_pin():
    def get(url, timeout):
        end = [179.99995, 0]
        steps = [{"maneuver": {"type": "depart"}, "geometry": {"coordinates": [[179.99, 0], end]}},
                 {"maneuver": {"type": "arrive"}, "geometry": {"coordinates": [end]}}]
        return {"routes": [{"distance": 900, "duration": 120, "legs": [{"steps": steps}]}]}

    result = travel.navigation.directions({"lat": 0, "lon": 179.99}, {"lat": 0, "lon": -179.99995}, get, "osrm")
    assert result["ok"] and "road_end_gap_m" not in result
