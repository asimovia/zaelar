"""Travel modes, handoffs and provider probes for the map."""

from enum import Enum
from threading import Lock
from time import monotonic
from urllib.parse import urlencode

from . import navigation


class Mode(Enum):
    """The member name is the wire mode, its values the Apple and OSM transport profiles."""

    driving = "driving", "car"
    walking = "walking", "foot"
    bicycling = "cycling", "bike"
    transit = "transit", None


def supports(mode):
    return isinstance(mode, str) and mode in Mode.__members__


def _point(place):
    lat, lon = navigation.coordinates(place["lat"], place["lon"])
    return f"{lat:.6f},{lon:.6f}"


def plan(target, mode="driving", origin=None):
    """External handoffs never borrow a car estimate. Without a starting point the device chooses one."""
    if not supports(mode):
        raise ValueError("unsupported travel mode")
    apple, osm = Mode[mode].value
    end = _point(target)
    google_args = {"api": "1", "destination": end, "travelmode": mode, "dir_action": "navigate"}
    apple_args = {"destination": end, "mode": apple}
    links = {}
    if origin is not None:
        start = _point(origin)
        google_args["origin"] = apple_args["source"] = start
        if osm:
            links["osm"] = "https://www.openstreetmap.org/directions?" + urlencode(
                {"engine": "fossgis_osrm_" + osm, "route": f"{start};{end}"})
    links["google"] = "https://www.google.com/maps/dir/?" + urlencode(google_args)
    links["apple"] = "https://maps.apple.com/directions?" + urlencode(apple_args)
    return {"mode": mode, "origin": origin, "links": links}


def _hit(lat, lon, name):
    lat, lon = navigation.coordinates(lat, lon)
    return {"lat": lat, "lon": lon, "found": str(name or "")[:120]}


def photon(query, timeout, get):
    data = get("https://photon.komoot.io/api/?" + urlencode({"q": query, "limit": 1}), timeout)
    if not data["features"]:
        return None
    feature = data["features"][0]
    lon, lat = feature["geometry"]["coordinates"][:2]
    props = feature.get("properties") or {}
    parts = [props.get("name"), props.get("street"), props.get("city") or props.get("locality"), props.get("state")]
    return _hit(lat, lon, ", ".join(dict.fromkeys(x for x in parts if x)))   # the place's own name first, never its town alone


_PROMINENCE_MARGIN = 0.1          # a candidate this close in prominence to the first is as likely


#: What tells two places of one name apart, coarse to fine: the town, then the province or region, then the country.
_LEVELS = (("city", "town", "village", "municipality"), ("county", "province", "state_district", "state"), ("country",))


def _label(row, depth=len(_LEVELS)):
    """«Name, town, province, country» to `depth` levels — what the voice says back so he hears which place it took."""
    address, name = row.get("address") or {}, row.get("name") or str(row.get("display_name") or "").partition(",")[0]
    parts = [name] + [next((address[k] for k in keys if address.get(k)), "") for keys in _LEVELS[:depth]]
    return ", ".join(dict.fromkeys(x for x in parts if x))[:120]


def _distinct(rows):
    """Places as prominent as the first, each named deep enough to tell apart; one returned twice is one."""
    rank = [r.get("importance") if isinstance(r.get("importance"), (int, float)) else None for r in rows]
    near = [r for r, x in zip(rows, rank) if rank[0] is not None and x is not None and x >= rank[0] - _PROMINENCE_MARGIN]
    places = list({_label(r): r for r in reversed(near)}.values())[::-1]
    if len(places) < 2:
        return []
    named = []
    for depth in range(1, len(_LEVELS) + 1):     # each one says more than the name they share, and no two alike
        named = [_label(r, depth) for r in places]
        if len(set(named)) == len(places) and all(x != _label(r, 0) for x, r in zip(named, places)):
            break
    return named


def nominatim(query, timeout, get):
    data = get("https://nominatim.openstreetmap.org/search?" + urlencode(
        {"q": query, "format": "json", "limit": 5, "addressdetails": 1}), timeout)
    if not data:
        return None
    row = data[0]
    hit = _hit(row["lat"], row["lon"], row.get("display_name"))
    hit["label"] = _label(row, 1)
    if named := _distinct(data):
        hit["others"] = named[:4]
    return hit


def city(query, timeout, get):
    data = get("https://geocoding-api.open-meteo.com/v1/search?" + urlencode(
        {"name": query, "count": 1}), timeout)
    if not data.get("results"):
        return None
    row = data["results"][0]
    return _hit(row["latitude"], row["longitude"], row.get("name"))


# Each geocoder with the least interval its service allows between two calls (0: none stated). The first hit wins,
# so the one that ranks homonyms by prominence leads: a bare «Torre Eiffel» is the Paris tower there, while Photon's
# first hit was a street of that name elsewhere (V2-976, 2026-12-17). A provider whose interval has not passed is
# skipped, never waited for: a burst of places falls to the next one inside the action's deadline.
GEOCODERS = (("nominatim", nominatim, 1.0), ("photon", photon, 0.0), ("openmeteo", city, 0.0))

_LAST_CALL: dict[str, float] = {}
_LAST_LOCK = Lock()


def take_turn(provider, interval):
    """True when `provider` may be called now, recording the call; False while its declared interval runs."""
    if interval <= 0:
        return True
    with _LAST_LOCK:
        now = monotonic()
        if now - _LAST_CALL.get(provider, now - interval) < interval:
            return False
        _LAST_CALL[provider] = now
        return True


def _drive_probe(query, timeout, get):
    """A fixed route between public landmarks. Do not send a saved place or a device fix."""
    def bounded(url, **kwargs):
        return get(url, timeout=timeout)

    return navigation.directions({"lat": 52.5163, "lon": 13.3777}, {"lat": 52.52, "lon": 13.405}, bounded,
                                 navigation.routers()[0])


def check_providers(get):
    """Exercise each live adapter independently within the action budget."""
    report = []
    for provider, probe, *_ in (*GEOCODERS, (navigation.routers()[0], _drive_probe)):
        started = monotonic()
        try:
            status = "ok" if probe("Berlin", 1.5, get) else "empty"
        except navigation.INVALID + (AttributeError, OverflowError):
            status = "fail"
        report.append({"provider": provider, "status": status, "ms": round((monotonic() - started) * 1000)})
    return report
