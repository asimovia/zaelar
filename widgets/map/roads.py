"""What is on the road ahead of a guided trip: public traffic sources, one shape, matched to the route by road and distance.

Each source is one row of `SOURCES` (url, area, period, what it gives, its reader); each kind is one row of `KINDS` (how
long it is drawn, how long said, whether it is said with its direction unconfirmed). Another country is one more source
row; nothing else changes. An item is kept only on the route's own road (its name among the refs of the steps it lies
on) within `NEAR_M` of the route line, never on the other carriageway. Measured 2026-12-23 on six routes: the same
road lay at 5-16 m (median), 61 m at most; service roads and crossings at 5-53 m, set apart by their name.
"""
from __future__ import annotations

import logging
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from math import atan2, cos, degrees, hypot, radians

logger = logging.getLogger(__name__)

NEAR_M = 100                       # the route line to an item on the same road (measured max 61 m)
PLACE_M = 400                      # the route line to a place of his beside it (a service area lies 100–400 m off)
ENDS_M = 500                       # a place this near where the route starts or ends is never said: home, every trip
STALE_DAYS = 30                    # a closure or a closed lane this long without a new version: drawn only

# Kind → {drawn: hours it is drawn (None: while the source says active), said: hours it is said (0: never; None: while
# active), loose: said with its direction unconfirmed}. Age is counted from the source's last version of the item.
KINDS = {
    "stopped": {"drawn": 6, "said": 2},          # median age 0.5 h: one of 5 h has almost surely moved on
    "accident": {"drawn": 24, "said": 6},        # one of 15 h said aloud discredits the rest
    "obstacle": {"drawn": 24, "said": 6},
    "congestion": {"drawn": 6, "said": 1},
    "closure": {"drawn": None, "said": None, "loose": True},   # a closed road matters whichever way it is said
    "lane_closed": {"drawn": None, "said": None},
    "camera": {"drawn": None, "said": None, "loose": True},    # a fixed camera watches the road: «on this road»
    "camera_section": {"drawn": None, "said": None, "whole": True},   # its way is its from → to; his only with both its
                                                                     # ends on the route: one off it never measures him
    "works": {"drawn": None, "said": 0},
    "weather": {"drawn": None, "said": 0},
    "other": {"drawn": 24, "said": 0},
    "place": {"drawn": None, "said": None, "reach": 3000},       # his saved place he asked to be told of (V2-980-T6):
                                                                 # never a source, never avoided, said about 3 km ahead
}
_ACTIVE_SAID = ("closure", "lane_closed")        # said while active, up to STALE_DAYS since their last version

# Coarse outlines (lat, lon), ±10 km: what decides which source covers a stretch, and where no source does.
_SPAIN = ((43.79, -7.70), (43.6, -5.8), (43.45, -3.5), (43.38, -1.79), (43.05, -1.3), (42.85, -0.3), (42.7, 0.7),
          (42.45, 3.2), (41.9, 3.25), (41.2, 1.9), (40.5, 0.6), (39.6, -0.2), (38.8, 0.3), (37.6, -0.6), (36.7, -2.0),
          (36.7, -4.4), (36.0, -5.6), (36.2, -6.3), (37.2, -7.45), (38.2, -7.1), (38.8, -7.3), (39.7, -7.5),
          (40.2, -6.9), (41.0, -6.9), (41.6, -6.2), (42.0, -6.8), (41.85, -8.2), (42.1, -8.9), (42.9, -9.3),
          (43.4, -8.4))
_ISLANDS = (((38.6, 1.1), (40.1, 1.1), (40.1, 4.4), (38.6, 4.4)), ((27.6, -18.2), (29.5, -18.2), (29.5, -13.3), (27.6, -13.3)))
_BASQUE = ((43.45, -3.45), (43.38, -1.79), (43.05, -1.75), (42.8, -2.3), (42.47, -2.6), (42.6, -3.3), (43.0, -3.45))
_CATALONIA = ((42.85, 0.65), (42.45, 3.2), (41.9, 3.25), (41.2, 1.9), (40.52, 0.5), (40.6, 0.2), (41.3, 0.35),
              (42.0, 0.4), (42.7, 0.65))
AREAS = {"es-dgt": {"in": (_SPAIN,) + _ISLANDS, "out": (_BASQUE, _CATALONIA)}, "es-cat": {"in": (_CATALONIA,), "out": ()}}


def _inside(lat, lon, poly):
    hit = False
    for (a, b), (c, d) in zip(poly, poly[1:] + poly[:1]):
        if (a > lat) != (c > lat) and lon < (d - b) * (lat - a) / (c - a) + b:
            hit = not hit
    return hit


def covers(area, lat, lon):
    a = AREAS[area]
    return any(_inside(lat, lon, p) for p in a["in"]) and not any(_inside(lat, lon, p) for p in a["out"])


def _stamp(text):
    try:
        return datetime.fromisoformat(str(text).strip().replace("Z", "+00:00")).timestamp()
    except ValueError:
        try:
            return datetime.strptime(str(text).strip(), "%a, %d %b %Y %H:%M:%S %Z").timestamp()
        except ValueError:
            return None


_NAMED = {"northBound": 0, "northEastBound": 45, "eastBound": 90, "southEastBound": 135, "southBound": 180,
          "southWestBound": 225, "westBound": 270, "northWestBound": 315}


def _bearing(a, b):
    return (degrees(atan2((b[1] - a[1]) * cos(radians(a[0])), b[0] - a[0])) + 360) % 360


def _records(text, tag, need="id"):
    """Each `tag` element carrying the attribute `need` (a nested one of the same name is part of it) as
    {field: [texts]} plus its attributes, the tree freed as it is read."""
    parser = ET.XMLPullParser(("end",))
    for i in range(0, len(text), 1 << 16):
        parser.feed(text[i:i + (1 << 16)])
        for _, el in parser.read_events():
            if el.tag.rsplit("}", 1)[-1] != tag or need not in el.attrib:
                continue
            f = {"@": {k.rsplit("}", 1)[-1]: v for k, v in el.attrib.items()}, "@ends": {}}
            for e in el.iter():
                name = e.tag.rsplit("}", 1)[-1]
                if e.text and e.text.strip():
                    f.setdefault(name, []).append(e.text.strip())
                if name in ("from", "to"):           # a stretch's two ends by name: its file gives `to` first
                    got = {x.tag.rsplit("}", 1)[-1]: x.text for x in e.iter() if x.tag.endswith(("latitude", "longitude"))}
                    if "latitude" in got and "longitude" in got:
                        f["@ends"][name] = (float(got["latitude"]), float(got["longitude"]))
            el.clear()
            yield f


def _first(f, *names):
    return next((f[n][0] for n in names if f.get(n)), "")


def _points(f):
    """A stretch as from → to; anything else as its points."""
    ends = f.get("@ends") or {}
    if "from" in ends and "to" in ends:
        return [ends["from"], ends["to"]]
    return [(float(a), float(b)) for a, b in zip(f.get("latitude", []), f.get("longitude", []))]


def _run(f):
    """The way a stretch runs, from → to; None for a point or two ends at one place."""
    pts = _points(f)
    return _bearing(pts[0], pts[1]) if len(pts) == 2 and pts[0] != pts[1] and f.get("@ends") else None


_DGT_KIND = {"vehicleStuck": "stopped", "brokenDownVehicle": "stopped", "vehicleOnFire": "accident",
             "accident": "accident", "roadClosed": "closure", "carriagewayClosures": "closure",
             "laneClosures": "lane_closed", "singleAlternateLineTraffic": "lane_closed", "narrowLanes": "lane_closed",
             "doNotUseSpecifiedLanesOrCarriageways": "lane_closed", "lanesDeviated": "lane_closed",
             "slowTraffic": "congestion", "queuingTraffic": "congestion", "stationaryTraffic": "congestion",
             "heavyTraffic": "congestion", "roadworks": "works", "snowploughsInUse": "works", "poorEnvironment": "weather"}
_DGT_FAMILY = (("Accident", "accident"), ("VehicleObstruction", "stopped"), ("AbnormalTraffic", "congestion"),
               ("Obstruction", "obstacle"), ("Maintenance", "works"), ("Roadworks", "works"),
               ("Environment", "weather"), ("Winter", "weather"), ("Weather", "weather"))


def read_dgt(text):
    """DGT situations (DATEX II v3). What he must know first: a closed road; works are works (a snowplough filed with
    the cause «object on the road» included); else the cause (a lane closed by a stopped vehicle is a stopped vehicle),
    then what it does to the lanes, then the rest."""
    for f in _records(text, "situationRecord"):
        manage = _first(f, "roadOrCarriagewayOrLaneManagementType")
        cause = next((k for n in ("vehicleObstructionType", "accidentType", "obstructionType", "abnormalTrafficType")
                      for d in f.get(n, []) if (k := _DGT_KIND.get(d, "obstacle" if n == "obstructionType" else None))
                      in ("stopped", "accident", "obstacle", "congestion")), None)
        detail = manage or _first(f, "vehicleObstructionType", "accidentType", "obstructionType", "abnormalTrafficType",
                                  "roadMaintenanceType", "causeType")
        general = _first(f, "causeType")              # the record's own detail first: a snowplough is works, though
        family = f["@"].get("type", "")               # its general cause reads «obstruction»
        works = "Maintenance" in family or "Roadworks" in family   # what the record IS: works carry their cause
        kind = ("closure" if _DGT_KIND.get(manage) == "closure" else "works" if works else cause or _DGT_KIND.get(manage)
                or _DGT_KIND.get(_first(f, "roadMaintenanceType")) or next((k for part, k in _DGT_FAMILY if part in family), None)
                or _DGT_KIND.get(general) or ("obstacle" if "bstruction" in general else "other"))
        until = _stamp(_first(f, "overallEndTime"))
        named = _NAMED.get(_first(f, "tpegDirection"))     # its named way, else both, else its from → to
        yield {"id": "dgt:" + f["@"].get("id", ""), "kind": kind, "road": _first(f, "roadName"),
               "way": named if named is not None else "both" if _first(f, "tpegDirectionRoad") == "both" else _run(f),
               "points": _points(f), "since": _stamp(_first(f, "situationRecordVersionTime", "overallStartTime")),
               "until": until, "active": _first(f, "validityStatus") != "suspended", "detail": detail}


def read_cameras(text):
    """DGT fixed cameras: points, and average-speed stretches whose way is their from → to."""
    for f in _records(text, "predefinedLocation"):
        ident = f["@"].get("id", "")
        if not ident.startswith("GUID_"):
            continue
        pts = _points(f)
        section = "VelocidadMedia" in ident or "CVM_" in ident or len(pts) > 1
        road = _first(f, "roadNumber") or next((v for v in f.get("value", []) if v[:1].isalpha() and "-" in v), "")
        yield {"id": "cam:" + ident, "kind": "camera_section" if section else "camera", "road": road,
               "way": _run(f) if section else None, "points": pts, "since": None, "until": None, "active": True,
               "detail": "average speed" if section else "fixed"}


_SCT_KIND = {"Retenció": "congestion", "Accident": "accident", "Obstacle": "obstacle"}


def read_sct(text):
    """Servei Català de Trànsit: one point per row, both ways or a way along the kilometre points."""
    for f in _records(text, "mct2_v_afectacions_data", need="fid"):
        lon, lat = (float(x) for x in _first(f, "coordinates").split(",")[:2])
        sort, what = _first(f, "descripcio_tipus"), _first(f, "descripcio")
        kind = "closure" if "tallada" in what.lower() else _SCT_KIND.get(sort, "works" if sort == "Obres" else "other")
        yield {"id": "sct:" + _first(f, "identificador"), "kind": kind, "road": _first(f, "carretera"),
               "way": "both" if _first(f, "sentit").startswith("Amb") else None, "points": [(lat, lon)],
               "since": _stamp(_first(f, "data")), "until": None, "active": True, "detail": what}


# One row per source: another country is another row. `gives` groups what one source can stand in for. `keep`: how old
# its last good read may be and still be told (with its own hour) while a new read is late or failed — three missed
# incident beats (the said times start at 1 h), a week of cameras (they move seldom).
SOURCES = (
    {"id": "dgt", "name": "DGT", "url": "https://nap.dgt.es/datex2/v3/dgt/SituationPublication/datex2_v37.xml",
     "area": "es-dgt", "period": 180, "keep": 900, "gives": "incidents", "read": read_dgt},
    {"id": "dgt-cameras", "name": "DGT", "area": "es-dgt", "period": 86400, "keep": 7 * 86400, "gives": "cameras",
     "read": read_cameras,
     "url": "https://nap.dgt.es/datex2/dgt/PredefinedLocationsPublication/radares/content.xml"},
    {"id": "sct", "name": "Servei Català de Trànsit", "url": "https://www.gencat.cat/transit/opendata/incidenciesGML.xml",
     "area": "es-cat", "period": 180, "keep": 900, "gives": "incidents", "read": read_sct},
)

_cache: dict[str, dict] = {}         # per source, its last good read {"at", "ok", "items"}
_failed: dict[str, float] = {}       # per source, when its last read failed: retried after 30 s
_locks = {s["id"]: threading.Lock() for s in SOURCES}


def _last(source, now):
    """Its last good read while its row's `keep` allows, with ITS hour; else unread: never «nothing ahead»."""
    good = _cache.get(source["id"])
    return good if good and now - good["at"] <= source["keep"] else {"at": now, "ok": False, "items": []}


def fresh(source, fetch, now=None, budget=6.0):
    """The source's items, read at most once per its period and at most one read under way, which nobody waits for:
    meanwhile, and when it fails, the last good read stands (`_last`)."""
    now, sid = now or time.time(), source["id"]
    good = _cache.get(sid)
    if (good and now - good["at"] < source["period"]) or now - _failed.get(sid, 0) < 30:
        return _last(source, now)
    if not _locks[sid].acquire(blocking=False):          # a read under way (one that drips holds it): not waited for
        return _last(source, now)
    try:
        got = fetch(source["url"], headers={"Accept": "application/xml"}, timeout=min(6.0, budget))
        if got["status"] >= 400 or got.get("truncated"):
            raise OSError(f"HTTP {got['status']}" if got["status"] >= 400 else "answer cut")
        _cache[sid] = {"at": now, "ok": True, "items": [x for x in source["read"](got["text"]) if x["points"] and x["road"]]}
        _failed.pop(sid, None)
        return _cache[sid]
    except (OSError, ValueError, ET.ParseError) as exc:
        logger.info(f"map: road source {sid} unread ({type(exc).__name__})")
        _failed[sid] = now
        return _last(source, now)
    finally:
        _locks[sid].release()


def _norm(road):
    return "".join(ch for ch in str(road or "").upper() if ch.isalnum())


_CELL = 0.02          # degrees: the grid a route's segments are filed under, so an item looks only at its own cell


def prepare(steps):
    """A route as its line, the steps' road refs, the metres left to its end from each point, and a grid of segments."""
    pts, owner = [], []
    for i, step in enumerate(steps[:-1]):
        for lon, lat in step["points"]:
            if not pts or pts[-1] != (lat, lon):
                pts.append((lat, lon))
                owner.append(i)
    names = [{_norm(x) for x in str(s.get("ref") or "").replace("/", ";").split(";") if x.strip()} for s in steps]
    refs = [str(s.get("ref") or "").replace("/", ";").split(";")[0].strip() for s in steps]
    left, grid = [0.0] * len(pts), {}
    for k in range(len(pts) - 2, -1, -1):
        left[k] = left[k + 1] + _metres(pts[k], pts[k + 1])
    for k in range(len(pts) - 1):
        (a, b), (c, d) = pts[k], pts[k + 1]
        for x in range(int(min(a, c) // _CELL) - 1, int(max(a, c) // _CELL) + 2):
            for y in range(int(min(b, d) // _CELL) - 1, int(max(b, d) // _CELL) + 2):
                grid.setdefault((x, y), []).append(k)
    return {"pts": pts, "owner": owner, "names": names, "refs": refs, "left": left, "grid": grid}


def _metres(p, q):
    return hypot((q[1] - p[1]) * 111320 * cos(radians(p[0])), (q[0] - p[0]) * 111320)


def _nearest(route, lat, lon):
    """(metres off the line, segment, fraction along it) of a point, among the segments filed in its cell."""
    best = None
    for k in route["grid"].get((int(lat // _CELL), int(lon // _CELL)), ()):
        (a, b), (c, d) = route["pts"][k], route["pts"][k + 1]
        s = 111320 * cos(radians(a))
        dx, dy, px, py = (d - b) * s, (c - a) * 111320, (lon - b) * s, (lat - a) * 111320
        t = max(0.0, min(1.0, (px * dx + py * dy) / ((dx * dx + dy * dy) or 1)))
        off = hypot(px - t * dx, py - t * dy)
        if best is None or off < best[0]:
            best = (off, k, t)
    return best


def _way(item, route, k):
    if item["way"] == "both":
        return "both"
    if item["way"] is None:
        return "unconfirmed"
    turn = abs((item["way"] - _bearing(route["pts"][k], route["pts"][k + 1]) + 180) % 360 - 180)
    return "yours" if turn <= 67.5 else "against" if turn >= 112.5 else "unconfirmed"


def _timing(item, now):
    """(drawn, said) for an item now, from its kind's row and its age since the source's last version."""
    spec = KINDS[item["kind"]]
    if not item["active"] or (item["until"] and item["until"] < now):
        return False, False
    age = (now - item["since"]) / 3600 if item["since"] else 0.0
    drawn = spec["drawn"] is None or age <= spec["drawn"]
    said = spec["said"] != 0 and (age <= spec["said"] if spec["said"] is not None else True)
    if item["kind"] in _ACTIVE_SAID and item["since"] and age > STALE_DAYS * 24:
        said = False
    return drawn, said


def ahead(route, at, sources, now=None):
    """The items on this route ahead of `at` ((lat, lon) or None for the whole route), nearest first, and the
    stretches where a kind of source is missing or unread: {"items", "gaps", "read"}."""
    now = now or time.time()
    here = position(route, at)
    found = []
    for source, got in sources:
        for it in got["items"]:
            drawn, said = _timing(it, now)
            row = KINDS[it["kind"]]                              # a kind that is whole or nothing: all of it on
            if drawn and (hit := _on_route(route, it)) and (hit[4] or not row.get("whole")):   # the route, or it is not his
                found.append((source, it, said and (hit[0] != "unconfirmed" or bool(row.get("loose"))), hit[:4]))
    # One place, one item: of one kind within 300 m, the one said wins, then the one whose source moved last.
    found.sort(key=lambda f: (not f[2], -(f[1]["since"] or 0)))
    items = []
    for source, it, said, (way, start, end, at) in found:
        if end > here or any(x["kind"] == it["kind"] and abs(x["left"] - min(start, here)) < 300 for x in items):
            continue                                     # all of it behind him, or that place already has its item
        inside = start > here                            # its start behind, its end ahead: he is in it
        items.append({"id": it["id"], "kind": it["kind"], "road": it["road"], "way": way, "lat": at[0], "lon": at[1],
                      "left": round(min(start, here)), "end": round(end), "inside": inside,
                      "ahead": 0 if inside else round(here - start), "since": it["since"], "source": source["name"],
                      "said": said})
    items.sort(key=lambda x: x["ahead"])
    return {"items": items, "gaps": gaps(route, sources, here), "read": [
        {"source": s["name"], "gives": s["gives"], "at": g["at"], "ok": g["ok"]} for s, g in sources]}


def position(route, at):
    """His metres left to the route's end, from where he is (the route's start with no position)."""
    mine = _nearest(route, *at) if at else None
    return route["left"][0] if not mine else route["left"][mine[1]] - mine[2] * _metres(*route["pts"][mine[1]:mine[1] + 2])


def on_line(route, lat, lon, near):
    """(segment, the way the route runs there, its road, metres left) of a point within `near` of the line, else None."""
    if not (hit := _nearest(route, lat, lon)) or hit[0] > near:
        return None
    _, k, t = hit
    a, b = route["pts"][k], route["pts"][k + 1]
    return k, round(_bearing(a, b)), route["refs"][route["owner"][k]], route["left"][k] - t * _metres(a, b)


def places(route, here, saved, ends):
    """His saved places he asked to be told of (`tell`), ahead of him within PLACE_M of the line and on his side of it
    (the way he was going when he saved one, against the route's there): never one beside the route's start, its end
    or his destination (`ends`). Not a source: they count in no gap and T7 never avoids one."""
    out = []
    for p in saved:
        pt = (p["lat"], p["lon"])
        if not p.get("tell") or any(_metres(pt, e) < ENDS_M for e in (route["pts"][0], route["pts"][-1], *ends)):
            continue
        if not (hit := on_line(route, *pt, PLACE_M)) or hit[3] >= here:
            continue                                         # off his route, or behind him
        way = _way({"way": p.get("way")}, route, hit[0])
        if way != "against":
            out.append({"id": "place:" + p["placeId"], "kind": "place", "name": p["name"], "road": "", "way": way,
                        "lat": p["lat"], "lon": p["lon"], "left": round(hit[3]), "end": round(hit[3]), "inside": False,
                        "ahead": round(here - hit[3]), "since": None, "source": "", "said": True,
                        "reach": KINDS["place"]["reach"]})
    return out


def _on_route(route, it):
    """(way, metres left at its start, at its end, its start on the line) of an item on HIS road within NEAR_M of the
    route and not against it, or None. Its start is its point farthest from the route's end; its end, the nearest."""
    hits = []
    for lat, lon in it["points"]:
        if not (hit := _nearest(route, lat, lon)) or hit[0] > NEAR_M:
            continue
        _, k, t = hit
        step = route["owner"][k]
        if _norm(it["road"]) not in set().union(*route["names"][max(0, step - 1):step + 2]):
            continue
        (a, b), (c, d) = route["pts"][k], route["pts"][k + 1]
        hits.append((route["left"][k] - t * _metres((a, b), (c, d)), k, (round(a + (c - a) * t, 6), round(b + (d - b) * t, 6))))
    if not hits:
        return None
    first, last = max(hits), min(hits)
    way = _way(it, route, first[1])
    return None if way == "against" else (way, first[0], last[0], first[2], len(hits) == len(it["points"]))


def gaps(route, sources, here=None):
    """The kilometres ahead, per kind of source, that no source of that kind covers or that its source left unread."""
    out, pts, left = {}, route["pts"], route["left"]
    stride = max(1, len(pts) // 400)                 # a sample every ~1/400 of the route, its stretch's length
    for k in range(0, len(pts) - 1, stride):
        if here is not None and left[k] > here:
            continue
        lat, lon = pts[k]
        km = (left[k] - left[min(k + stride, len(pts) - 1)]) / 1000
        for gives in {s["gives"] for s in SOURCES}:
            mine = [g for s, g in sources if s["gives"] == gives and covers(s["area"], lat, lon)]
            why = "no_source" if not mine else "unread" if not any(g["ok"] for g in mine) else ""
            if why:
                out[(gives, why)] = out.get((gives, why), 0.0) + km
    return [{"gives": g, "why": w, "km": round(km)} for (g, w), km in out.items() if km >= 1]


BUDGET_S = 6.0      # all the sources together, inside the action's 8 s: one that hangs is unread, the rest still told


def for_route(route, fetch, budget=BUDGET_S):
    """The sources whose area the route crosses, read at once, fresh or from their cache, within one shared budget;
    one not back by then is unread (its read goes on and fills the cache for the next beat): [(source, got)]."""
    from concurrent.futures import ThreadPoolExecutor, TimeoutError as Late
    stride = max(1, len(route["pts"]) // 200)
    sample = route["pts"][::stride] + route["pts"][-1:]
    wanted = [s for s in SOURCES if any(covers(s["area"], lat, lon) for lat, lon in sample)]
    if not wanted:
        return []
    pool, until = ThreadPoolExecutor(max_workers=len(wanted)), time.time() + budget
    jobs = [(s, pool.submit(fresh, s, fetch, None, budget)) for s in wanted]
    out = []
    for s, job in jobs:
        try:
            out.append((s, job.result(timeout=max(0.0, until - time.time()))))
        except Late:
            logger.info(f"map: road source {s['id']} late")
            out.append((s, _last(s, time.time())))         # its last good read, with its hour, or unread
    pool.shutdown(wait=False)
    return out
