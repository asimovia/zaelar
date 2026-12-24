"""Resolve a single destination and return a driving route to the requesting screen."""

import logging
import os
import time
from html.parser import HTMLParser
from itertools import pairwise
from math import asin, ceil, cos, radians, sin, sqrt
from urllib.parse import parse_qs, unquote_plus, urlsplit

from .. import access
from . import beside, roads

logger = logging.getLogger(__name__)


def coordinates(lat, lon):
    lat, lon = float(lat), float(lon)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("outside the map")
    return lat, lon


class _Links(HTMLParser):
    """The sharing page's own destination, never a link found in its body."""

    url = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link" and a.get("rel") == "canonical":
            self.url = a.get("href")
        elif tag == "meta" and a.get("property") == "og:url":
            self.url = a.get("content")


def link_target(raw, fetch):
    url = urlsplit(raw)
    if url.scheme != "https":
        raise ValueError("expected an HTTPS map link")
    if url.netloc in ("maps.app.goo.gl", "goo.gl"):
        response = fetch(raw, timeout=3)
        if response["status"] >= 400:
            raise ValueError("no share page")
        landed = urlsplit(response.get("url") or "")
        if landed.netloc in ("", "maps.app.goo.gl", "goo.gl"):
            links = _Links()
            links.feed(response["text"])
            landed = urlsplit(links.url or "")
        url = landed
    if url.scheme != "https" or url.netloc not in LINK_TARGETS:
        raise ValueError("unsupported map")
    return LINK_TARGETS[url.netloc](url, parse_qs(url.query))


def _apple(url, q):
    pin = q.get("coordinate") if url.path.rstrip("/") == "/place" else None
    return (q.get("destination") or q.get("daddr") or pin or q.get("q") or [""])[0]


def _osm(url, q):
    if url.path.rstrip("/") != "/directions":
        raise ValueError("expected directions")
    return (q.get("route") or [""])[0].rpartition(";")[2]


def _google(url, q):
    for key in ("destination", "daddr", "query", "q"):
        if key in q:
            return q[key][0]
    # The @ coordinates position the camera. Only a pin names the destination.
    path = unquote_plus(url.path)
    if "!3d" in path and "!4d" in path:
        lat, _, lon = path.rsplit("!3d", 1)[1].partition("!4d")
        return lat + "," + lon.partition("!")[0].partition("/")[0]
    return path.partition("/maps/place/")[2].partition("/")[0]


# Each adapter owns its accepted hosts, including aliases used by shared links.
ADAPTERS = ((_apple, ("maps.apple.com",)), (_osm, ("www.openstreetmap.org",)),
            (_google, ("www.google.com", "google.com", "maps.google.com")))
LINK_TARGETS = {host: read for read, hosts in ADAPTERS for host in hosts}


def destination(raw, fetch, geocode, deadline):
    name = str(raw or "").strip()
    if "://" in name:
        name = link_target(name, fetch).strip()
    if not name or len(name) > 240 or "://" in name:
        raise ValueError("missing destination")
    pair = coordinate_pair(name)
    if pair:
        return {"name": name, "lat": pair[0], "lon": pair[1]}
    return _address(name, geocode, deadline)


def coordinate_pair(name):
    """Distinguish a non-numeric address from a pair outside the world. The latter must not be geocoded."""
    first, sep, last = name.partition(",")
    if not sep or "," in last:
        return None
    try:
        lat, lon = float(first), float(last)
    except ValueError:
        logger.debug("map: nonnumeric pair, resolving as an address")
        return None
    return coordinates(lat, lon)


class Unreachable(OSError):
    """No provider answered within the budget: the service is down for now, the place may well exist."""


class Ambiguous(ValueError):
    """The geocoder's candidates (its args) are materially different places: which one is his to say."""


def _address(name, geocode, deadline):
    hit = geocode(name, deadline)
    if not hit:
        raise ValueError("unknown place")
    if hit.get("others"):
        raise Ambiguous(*hit["others"])
    lat, lon = coordinates(hit["lat"], hit["lon"])
    return {"name": hit.get("label") or hit.get("found") or name, "lat": lat, "lon": lon}


_ARRIVAL_M = 20


def _metres(point, other):
    """Great-circle separation between GeoJSON positions, including across the date line."""
    lon, lat = point
    a, b = map(radians, coordinates(lat, lon))
    lon, lat = other
    c, d = map(radians, coordinates(lat, lon))
    half_chord_sq = sin((a - c) / 2) ** 2 + cos(a) * cos(c) * sin((b - d) / 2) ** 2
    return 2 * 6_371_000 * asin(min(1, sqrt(half_chord_sq)))


# Driving routers in their default order. The installation names its preferred one in ZAELAR_MAP_ROUTER (an unknown
# name is ignored); one that fails falls to the next (CRIT-K46). OSRM's public demo is provisional, declared as such.
ROUTERS = {"osrm": "https://router.project-osrm.org/route/v1/driving/"}


def routers():
    return sorted(ROUTERS, key=lambda r: r != os.getenv("ZAELAR_MAP_ROUTER", "").strip().lower())


def route(origin, target, get):
    """A driving route from the first router that answers, with the router that gave it."""
    for provider in routers():
        try:
            return {**directions(origin, target, get, provider), "provider": provider}
        except INVALID as exc:
            failure = exc
            logger.debug(f"map: router {provider} failed ({type(exc).__name__})")
    raise failure


def directions(origin, target, get, provider):
    endpoint = ROUTERS[provider]
    lat, lon = coordinates(origin["lat"], origin["lon"])
    path = f"{lon},{lat};{target['lon']},{target['lat']}"
    data = get(endpoint + path +
               "?overview=false&steps=true&geometries=geojson", timeout=7)
    route = data["routes"][0]
    steps = []
    for step in route["legs"][0]["steps"]:
        turn = step["maneuver"]
        points = step["geometry"]["coordinates"]
        if not points:
            raise ValueError("missing geometry")
        steps.append({"name": step.get("name", ""), "ref": step.get("ref", ""), "type": turn["type"],
                      "modifier": turn.get("modifier", ""), "exit": turn.get("exit"), "points": points})
    if len(steps) < 2 or steps[-1]["type"] != "arrive":
        raise ValueError("incomplete route")
    # The screen follows the last nonzero segment. A separate arrival marker cannot extend it.
    end = next((b for step in reversed(steps[:-1])
                for b, a in pairwise(reversed(step["points"])) if a != b), None)
    if not end or _metres(end, steps[-1]["points"][-1]) > _ARRIVAL_M:
        raise ValueError("the arrival marker does not match the driving route")
    result = {"ok": True, "steps": steps, "distance": route["distance"], "duration": route["duration"]}
    # A building or plaza can lie beyond the last accessible road. Keep driving time and distance separate.
    gap = _metres(end, (target["lon"], target["lat"]))
    if gap > _ARRIVAL_M:
        result["road_end_gap_m"] = ceil(gap)
    return result


INVALID = (OSError, ValueError, TypeError, KeyError, IndexError, access.Refused)


WID = __package__.rsplit(".", 1)[-1]          # the widget's folder is its id
VIEWS = ("driving", "overview")               # how a guided trip is drawn; a new trip opens in the first


def not_reached(exc):
    """A destination not reached, said as its state (`say`): which place, a service down, or no such place."""
    if isinstance(exc, Ambiguous):
        return {"ok": False, "error": "ambiguous_destination", "options": list(exc.args),
                "say": "widgets.map.say_ambiguous", "say_args": {"options": " · ".join(exc.args)}}
    if isinstance(exc, Unreachable):
        return {"ok": False, "error": "places_unreachable", "say": "widgets.map.say_unreachable"}
    return {"ok": False, "error": "unknown_place", "say": "widgets.map.say_unknown_place"}


def _announce(db, p):    # the guiding screen's next turn, by the out-of-turn mouth
    g, text = db.get("guidance") or {}, str(p.get("text") or "").strip()[:160]
    if not g or g["trip"] != p.get("trip") or not text or (g.get("dev") and p.get("dev") != g["dev"]):
        return {"ok": False, "error": "Not the trip this screen guides"}
    from widgets import runtime                          # what each kind of announcement is: the manifest says it
    kind, kinds = str(p.get("kind") or "guidance"), ((runtime.get(WID) or {}).get("actions") or {}).get("announce", {}).get("kinds") or {}
    if kind not in kinds:
        return {"ok": False, "error": "unknown_kind", "kinds": sorted(kinds)}
    if (silenced := kinds[kind].get("silenced_by") == "muted") and db.get("muted"):                     # his silence calls the turns, never an alert
        return {"ok": True, "muted": True}
    from nucleo.pulse import say_soon                    # keyed by route revision: a reroute's step 1 is another turn
    tag = "turn" if kind == "guidance" else kind         # a turn stands while his voice is on: it asserts so, and his
    stands = {"detail": {"asserts": {"widget": WID, "at": time.time()}}} if silenced else {}   # mute withdraws it
    return {"ok": say_soon.notify_soon(text, key=f"map:{tag}:{g['trip']}:{p.get('route')}:{p.get('step')}",
                                       title="map", kind="info", ephemeral=True, push_=False, **stands)}


def _voice(db, muted, stamp, save):    # the route's own voice, HIS setting for every trip; the route keeps guiding
    db["muted"] = muted
    (db.get("guidance") or {}).pop("muted", None)
    db["updated"] = stamp(db.get("updated"))
    save(db)
    if muted:
        __import__("widgets.late_report", fromlist=["_"]).retract(WID)   # a turn already waiting no longer stands
    return {"ok": True, "muted": muted, **({"status": "the route's turns are silent from now on, on every trip, a turn "
            "already waiting included: say none of them; the route keeps guiding on screen"} if muted else {})}


def _turn_now(db):
    g = db.get("guidance") or {}
    if not g:
        return {"ok": False, "error": "no_route_guided", "say": "widgets.map.say_no_route"}
    from widgets import state_render
    got = [x["fields"] for x in state_render.read(WID, dev=g.get("dev") or None)["surfaces"]]
    if not (f := next((x for x in got if x.get("maneuver")), None)):     # why not: the state report.navigation holds
        return {"ok": False, "error": "turn_not_known_yet", "navigation": next((x.get("navigation") for x in got), ""),
                "say": "widgets.map.say_turn_not_known"}
    return {"ok": True, "turn": ", ".join(x for x in (f.get("turn_in"), f["maneuver"]) if x),
            "status": "he asked for it: say this turn to him now, as it is, even with the route's voice off"}


_ROUTES: dict = {}     # route id → its steps, then its prepared line: the routes this process gave, the last few


def _remember(route_id, steps):
    _ROUTES[route_id] = steps
    for old in list(_ROUTES)[:-6]:
        _ROUTES.pop(old, None)


def _prepared(route_id):
    got = _ROUTES.get(route_id)
    if isinstance(got, list):
        got = _ROUTES[route_id] = roads.prepare(got)
    return got


def _clock(t):
    return time.strftime("%H:%M", time.localtime(t)) if t else ""


POSITION_S = 900      # a position with no beat for 15 min (his card closed, his phone dead) answers nothing and goes
_HERE: dict = {}      # trip id → {at, route, ahead}: his position lives in this process with its routes, never on disk


def _road_ahead(db, p, fetch, save):
    """The trip's heartbeat (the guiding screen's `at`, kept with the trip until it ends) and his question (no `at`):
    what lies ahead on the route, by the public sources that cover it, and where none covers it or answered."""
    g = db.get("guidance")
    if not g:
        return {"ok": False, "error": "no_route_guided", "say": "widgets.map.say_no_route",
                "status": "no trip is under way: say so; his question starts no trip"}
    for trip in [t for t in _HERE if t != g["trip"]]:          # another trip's position: gone
        _HERE.pop(trip, None)
    if (heard := "at" in p) or p.get("ended"):
        if g["trip"] != p.get("trip") or (g.get("dev") and p.get("dev") != g["dev"]):
            return {"ok": False, "error": "Not the trip this screen guides"}
    if p.get("ended"):                                         # arrived: the heartbeat's last beat keeps no position
        return _forget()
    if heard:
        lat, lon = coordinates(p["at"]["lat"], p["at"]["lon"])
        _HERE[g["trip"]] = {"at": {"lat": lat, "lon": lon, "t": round(time.time()), "stopped": p.get("stopped") is True},
                            "route": str(p.get("route") or "")}
    here = _HERE.get(g["trip"]) or {}
    if not (at := here.get("at")) or at["t"] < time.time() - POSITION_S:
        _HERE.pop(g["trip"], None)                             # none yet, or no beat for 15 min: it answers nothing
        return {"ok": False, "error": "no_position_yet", "say": "widgets.map.say_no_position_yet"}
    if (route := _prepared(here["route"])) is None:            # a route this process never gave: the screen asks anew
        return {"ok": False, "error": "route_unknown"}
    got = roads.ahead(route, (at["lat"], at["lon"]), roads.for_route(route, fetch))
    mine = beside.places(route, roads.position(route, (at["lat"], at["lon"])), db.get("saved") or [], [(g["lat"], g["lon"])])
    got["items"] = sorted(got["items"] + mine, key=lambda x: x["ahead"])
    here["ahead"] = {"items": got["items"][:20], "gaps": got["gaps"], "read": got["read"], "t": at["t"]}
    return {"ok": True, **got} if heard else _told(here["ahead"])


_SAID = {"place": "his saved place", "stopped": "stopped vehicle", "congestion": "slow traffic", "closure": "road closed", "lane_closed": "lane closed",
         "camera": "fixed speed camera", "camera_section": "average speed camera", "works": "roadworks",
         "weather": "bad weather", "obstacle": "obstacle on the road", "other": "incident"}


FRESH_S = 20          # moving, a beat this old is still where he is for `learn here`
STOP_S = 60           # stopped, the screen beats every 30 s: a stop with no beat for longer is a silent screen, not him


def where_he_is(db):
    """Where he is for `learn here`: the trip's last beat if it is seconds old, or a stop's while the screen keeps
    beating (every 30 s stopped; a locked screen and he drove off: no beats, refused), with the way the route runs there and its road; else (None, why)."""
    g = db.get("guidance")
    if not g:
        return None, "here_no_trip"
    here, now = _HERE.get(g["trip"]) or {}, time.time()
    if not (at := here.get("at")) or at["t"] < now - (STOP_S if at["stopped"] else FRESH_S):
        return None, "here_unknown"
    on = (route := _prepared(here.get("route"))) and beside.on_line(route, at["lat"], at["lon"], beside.PLACE_M)
    return {"lat": at["lat"], "lon": at["lon"], "way": on[1] if on else None, "road": on[2] if on else ""}, ""


def _forget():
    """His position and what lay ahead of it go: arrived, stopped, or his location switch off."""
    _HERE.clear()
    return {"ok": True}


def _told(ahead):
    """His answer: each item with its road, distance, way, source and hour; a stretch with no data said as such."""
    items = [{"what": f"his saved place «{x['name']}»", "km_ahead": round(x["ahead"] / 1000, 1)} if x["kind"] == "place"
             else {"what": _SAID.get(x["kind"], x["kind"]), "road": x["road"], "km_ahead": round(x["ahead"] / 1000, 1),
                   "way": {"yours": "his way", "both": "both ways"}.get(x["way"], "way not confirmed"),
                   "since": _clock(x["since"]), "source": x["source"],
                   **({"inside": "he is in it now"} if x.get("inside") else {})} for x in ahead["items"]]
    unread = sorted({r["source"] for r in ahead["read"] if not r["ok"]})
    no_data = [f"{g['km']} km without {g['gives']} data" + (" (its source did not answer)" if g["why"] == "unread"
               else "") for g in ahead["gaps"]]
    return {"ok": True, "no_data": no_data, "unread": unread, "ahead": items,
            "as_of": _clock(min([r["at"] for r in ahead["read"] if r["ok"] and r["gives"] == "incidents"] or [ahead["t"]])),
            # its incidents' oldest read: a fixed camera needs no hour
            "sources": sorted({r["source"] for r in ahead["read"] if r["ok"]}),
            "status": ("first say where there is no data (no_data, unread): there, nothing is known, which is never "
                       "«nothing listed»; then " if no_data or unread else "") +
                      "say what is ahead as listed, nearest first, each with its source and hour (his own saved place: its name and distance "
                      "only); a way not confirmed is said as such; never that the road is clear"}


def trip_act(action, db, p, *, get, stamp, save, location_on, fetch=None):
    """The trip's acts (route, announce, voice, stop, turn): its receipt, or None for an act that is not the trip's."""
    if action == "directions":               # each calculation is its own route id, whichever screen asks
        target = db.get("guidance")
        if not target or target["trip"] != p.get("trip") or target.get("mode", "driving") != "driving":
            return {"ok": False, "error": "No matching trip"}
        if not location_on():          # his switch is checked here, before a fix reaches any router
            return {**_forget(), "ok": False, "error": "location_off"}       # and his last position goes
        try:
            got = {**route(p.get("origin"), target, get), "route": f"{time.time_ns():x}"}
            _remember(got["route"], got["steps"])
            return got
        except INVALID as exc:    # a router that answered «no route» is not one that never answered
            return {"ok": False, "error": "no_route" if isinstance(exc, (ValueError, KeyError, IndexError))
                    else "router_unreachable"}
    if action in ("announce", "mute_guidance", "unmute_guidance"):   # the route's turns: said (a late screen's refused)
        return _announce(db, p) if action == "announce" else _voice(db, action == "mute_guidance", stamp, save)
    if action == "stop_navigation":
        if p.get("trip") and (db.get("guidance") or {}).get("trip") != p["trip"]:
            return {"ok": False, "error": "Trip changed"}
        db.pop("guidance", None), _forget()
        db["updated"] = stamp(db.get("updated"))
        save(db)
        return {"ok": True}
    if action in ("road_ahead", "road_beat"):    # his question / the screen's heartbeat; nothing while his switch is off
        p = p if action == "road_beat" else {}
        return _road_ahead(db, p, fetch, save) if location_on() else {**_forget(), "ok": False, "error": "location_off"}
    if action == "repeat_turn":            # he asked: the turn the panel shows, heard even with the route's voice off
        return _turn_now(db)
    if action == "set_view":               # how the trip is drawn, his for this trip: the route itself is not touched
        if (view := p.get("view")) not in VIEWS:
            return {"ok": False, "error": "bad_view", "views": list(VIEWS)}
        if not (g := db.get("guidance")):
            return {"ok": False, "error": "no_route_guided", "say": "widgets.map.say_no_route"}
        g["view"], db["updated"] = view, stamp(db.get("updated"))
        save(db)
        return {"ok": True, "view": view}
    return None
