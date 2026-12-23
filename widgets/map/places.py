"""Saved places are independent of the current pins. A name resolves locally only when exact and unique."""
from __future__ import annotations

import re
import unicodedata
import urllib.parse

from nucleo import runtime_ids

from . import navigation, travel, sheet as _sheet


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


MAX_PLACES = 12


def numbered(db, identify):      # each pin's number, name and id: a caller with no screen selects by the id
    return [f"{i + 1}. {p['name']} (placeId {identify(p)})" for i, p in enumerate(db.get("places") or [])]


#: Sources a caller may NAME for the links of a call (principle 4: a preference for that call only). The map
#: itself is always drawn from OpenStreetMap; a named source only adds its own link per place to the result.
_LINK_SOURCES = {"google": "https://www.google.com/maps/search/?api=1&query="}


def _source_links(source, places):
    """Per-place links of the named source, or None when no (known) source was named."""
    base = _LINK_SOURCES.get(str(source or "").strip().lower())
    if not base:
        return None
    out = []
    for i, pl in enumerate(places):
        if "lat" in pl and "lon" in pl:
            q = f"{pl['lat']},{pl['lon']}"
        else:
            q = ", ".join(x for x in (pl.get("name"), pl.get("address")) if x)
        out.append(f"{i + 1}. {pl.get('name', '')}: {base}{urllib.parse.quote(q, safe=',')}")
    return out


def pin_act(action, db, p, identify, stamp, places_in, locate_all):
    """show, add and select: a receipt (the caller saves on «ok»), or None for an act that is not a pin's."""
    if action in ("show", "add"):
        raw = p.get("places")
        if isinstance(raw, str) and ("," in raw or re.search(r"\s(and|y|&)\s", raw, re.I)):
            # ONE text that may be SEVERAL places (demo pass 79, 2026-10-03, W1): «Griffith Observatory, Mount
            # Baldy, The Getty» was pinned as one place, and «highlight the second one» failed with «(1-1)» while
            # the model said it highlighted Mount Baldy. Splitting on commas is no answer — «Griffith Observatory,
            # Los Angeles» is ONE place with its city — so the call is sent back for a list, and the data-op loop
            # corrects it in the same turn. A JSON list sent as text is decoded at the payload door (contract).
            return {"ok": False, "error": "'places' must be a LIST with one entry per place — e.g. "
                                          "[{\"name\": \"Griffith Observatory\"}, {\"name\": \"Mount Baldy\"}] — "
                                          "a single text could be one place or several"}
        # V2-879 O1 — WHERE the places come from (`sheet.py`): the rows of the sheet, resolved here, or a free place
        # that is a row of the sheet on screen, or one he named; never the model's own over a sheet he is reading.
        ref, sheet, extra = p.get("rows"), _sheet.referent(p.get("sheet")), {}
        if ref not in (None, "", []):
            src = sheet if sheet and (sheet["items"] or sheet["live"]) else (_sheet.newest_with_rows() or sheet)
            got, unknown = _sheet.pick_rows(ref, src) if src else ([], [])
            if not got:
                return _sheet.refusal(src or {"title": "", "items": [], "live": False}, unknown)
            incoming = [_sheet.as_place(r) for r in got][:MAX_PLACES]
            extra = {"from_sheet": src["title"] or "results", "unknown_rows": unknown,
                     "rows_not_pinned": max(0, len(got) - MAX_PLACES)}
        else:
            incoming = places_in(p)
            if not incoming:
                return {"ok": False, "error": "no places arrived — send 'places' as a list of {name, address} "
                                              "(the address can be just the city: «Griffith Observatory, Los Angeles»), "
                                              "or 'rows' for places on the results sheet"}
            incoming, refused = _sheet.judge_free(incoming, sheet)
            for row in incoming:
                if not row.get("address") and "lat" not in row:
                    if held := named(db["saved"], row["name"]):
                        row.update(saved_pin(held))
            if not incoming:
                return _sheet.refusal(sheet, refused)
            extra = {"refused": refused} if refused else {}
        near = str(p.get("near") or p.get("city") or "").strip()
        placed, missed = locate_all(incoming, near)
        if not placed:
            return {"ok": False, "error": f"I could not find any of those on the map ({', '.join(missed)}) — "
                                          "send an address or the city with each name"}
        base = [] if action == "show" else list(db.get("places") or [])
        db["places"] = (base + placed)[:MAX_PLACES]
        if action == "show":
            db["title"] = str(p.get("title") or p.get("query") or "").strip()[:80]
            db["selected"] = 0
        db["misses"], db["updated"] = missed, stamp(db.get("updated"))
        out = {"ok": True, "places": numbered(db, identify), "not_found": missed, **{k: v for k, v in extra.items() if v}}
        links = _source_links(p.get("source"), db["places"])
        if links is not None:
            out["links"] = links
        return out
    if action != "select":
        return None
    ps = db.get("places") or []
    want = str(p.get("placeId") or "").strip()      # its id; a number or name is `ref_index`'s alias for it
    saved = next((r for r in db["saved"] if r["placeId"] == want), None)
    if saved:
        pin = saved_pin(saved)
        want = identify(pin)
        if not any(identify(row) == want for row in ps):
            if len(ps) >= MAX_PLACES:
                return {"ok": False, "error": "pin_limit"}
            db["places"] = ps = ps + [pin]
            db["updated"] = stamp(db["updated"])
    idx = next((i + 1 for i, x in enumerate(ps) if want and identify(x) == want), None)
    if idx is None:
        return {"ok": False, "error": "which one? pass its placeId (the map's places give it)",
                "places": numbered(db, identify)}
    db["selected"] = idx
    sel = ps[idx - 1]
    return {"ok": True, "selected": idx, "name": sel["name"], "address": sel.get("address", ""),
            "url": sel.get("url", "")}
