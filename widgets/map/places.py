"""Saved places are independent of the current pins. A name resolves locally only when exact and unique."""
from __future__ import annotations

import unicodedata

from nucleo import runtime_ids

from . import navigation, travel


class Refusal(ValueError):
    """The request cannot safely identify or update a place."""


def _key(value):
    return unicodedata.normalize("NFC", " ".join(str(value or "").split())).casefold()


def _names(place):
    return {_key(x) for x in [place["name"], *place["aliases"]]}


def named(saved, value):
    hits = [s for s in saved if _key(value) in _names(s)]
    if len(hits) > 1:
        raise Refusal("ambiguous_place")
    return hits[0] if hits else None


def _by_id(rows, pid):
    hits = [r for r in rows if r["placeId"] == pid]
    if len(hits) != 1:
        raise Refusal("ambiguous_place" if hits else "not_found")
    return hits[0]


def saved_pin(place):
    return {"savedId": place["placeId"], **{k: place[k] for k in ("name", "address", "lat", "lon")}}


def pins(db, identify):
    return [dict(row, id=pid, placeId=pid) for row in db["places"] if (pid := identify(row))]


def _point(p, rows, locate):
    """A supplied id is authoritative. Never geocode a stale id or silently replace malformed coordinates."""
    if p.get("placeId"):
        row = _by_id(rows, p["placeId"])
        lat, lon = navigation.coordinates(row["lat"], row["lon"])
        return dict(row, lat=lat, lon=lon)
    if "point" in p:
        try:
            lat, lon = navigation.coordinates(p["point"]["lat"], p["point"]["lon"])
        except navigation.INVALID as exc:
            raise Refusal("bad_coords") from exc
        return {"lat": lat, "lon": lon, "name": p.get("name") or f"{lat}, {lon}"}
    address = str(p.get("address") or "").strip()
    if not address:
        raise Refusal("missing_destination")
    return {**locate(address), "address": address}


def _learn(db, p, current, locate):
    saved = db["saved"]
    point = _point(p, saved + current, locate)
    old = next((row for row in saved if row["placeId"] == point.get("placeId")), None)
    if old and ("point" in p or p.get("address")):
        point = _point({**p, "placeId": None}, [], locate)
    name = str(p.get("name") or (old or point).get("name") or "").strip()[:120]
    if not name:
        raise Refusal("missing_name")
    aliases = p.get("aliases", (old or {}).get("aliases", []))
    if isinstance(aliases, str):
        aliases = aliases.split(",")
    if not isinstance(aliases, list):
        raise Refusal("invalid_aliases")
    labels = [str(x).strip()[:120] for x in aliases if isinstance(x, str) and x.strip()]
    entry = {"name": name, "aliases": list(dict.fromkeys(labels)), "address": point.get("address") or "",
             "lat": point["lat"], "lon": point["lon"]}
    for other in saved:
        if other is not old and _names(other) & _names(entry):
            raise Refusal("name_taken")
    if old:
        entry["placeId"] = old["placeId"]
        old.update(entry)
        for pin in db["places"]:
            if pin.get("savedId") == entry["placeId"]:
                pin.update(saved_pin(entry))
    else:
        entry["placeId"] = runtime_ids.new_id("plc", {r.get("placeId") for r in saved})   # stored ones stay opaque
        saved.append(entry)
    return {"place": entry}


def _route(db, target, screen=""):
    """One trip: its destination, its links and the screen that asked, which is the one that guides it."""
    plan = travel.plan(target, db["mode"], db["origin"])
    db["guidance"] = {**{k: target[k] for k in ("name", "lat", "lon")}, **plan, "trip": str(db["updated"]),
                      "dev": screen or (db.get("guidance") or {}).get("dev", "")}
    return _trip(db["guidance"])


def _trip(g):
    return {"destination": g["name"], "trip": g["trip"], "mode": g["mode"], "links": g["links"],
            "status": "guidance starts by itself on the screen that asked" if g["mode"] == "driving"
            else "external directions"}


def change(action, db, p, identify, locate, get, stamp, screen=""):
    """Return a receipt for a handled action or None to let the map handle its own pins."""
    saved, pid = db.get("saved", []), p.get("placeId")
    if action == "check_providers":
        db["providers"] = travel.check_providers(get)
        db["providers_checked_at"] = stamp(db["providers_checked_at"])
        return {"providers": db["providers"]}
    if action in ("forget", "resolve_place"):
        place = _by_id(saved, pid) if pid else named(saved, p.get("name"))
        if not place or (action == "forget" and not pid):
            raise Refusal("not_found")
        if action == "forget":
            saved.remove(place)
            return {"removed": pid}
        return {"place": place, "destination": f"{place['lat']},{place['lon']}"}
    if action == "learn":
        return _learn(db, p, pins(db, identify), locate)
    before = db.get("mode"), db.get("origin")
    if action == "set_mode" or (action == "navigate" and "mode" in p):
        if not travel.supports(p.get("mode")):
            raise Refusal("bad_mode")
        db["mode"] = p["mode"]
    elif action == "set_origin":
        origin = None
        if p.get("clear") is not True:
            point = None if pid or "point" in p else named(saved, p.get("address"))
            point = point or _point(p, saved + pins(db, identify), locate)
            origin = {k: point[k] for k in ("name", "lat", "lon")}
        db["origin"] = origin
    elif action != "navigate":
        return None
    if action != "navigate" and before == (db["mode"], db["origin"]):
        return {"mode": db["mode"], "origin": db["origin"]}
    if action == "navigate":
        name = str(p.get("destination") or "").strip()
        if bool(pid) == bool(name):
            raise Refusal("missing_destination")
        target = _by_id(saved + pins(db, identify), pid) if pid else named(saved, name) or locate(name)
        g = db.get("guidance") or {}       # the same destination, mode and origin: repeating the order keeps the trip
        if g and (g["lat"], g["lon"], g["mode"], g["origin"]) == (target["lat"], target["lon"], db["mode"], db["origin"]):
            g["dev"] = screen or g.get("dev", "")    # the trip stays; the screen asking now is the one that guides it
            g["asked"] = g.get("asked", 0) + 1       # and a screen stuck short of guiding tries again
            return _trip(g)
        db["updated"] = stamp(db["updated"])
        return _route(db, target, screen)
    db["updated"] = stamp(db["updated"])
    if db.get("guidance"):
        _route(db, db["guidance"])
    return {"mode": db["mode"], "origin": db["origin"]}
