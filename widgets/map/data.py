"""Map widget — a handful of places, pinned and numbered, on one map.

Built for the operator's demo script (2026-09-26): «Find me three things I might enjoy doing this weekend» →
«Show them on a map». The agent answered «I don't have a map widget». Places arrive by NAME and/or ADDRESS (what a
search or a results sheet carries); this layer geocodes them — Nominatim first (it ranks homonyms by prominence),
Photon as the stand-in, both OpenStreetMap, no key — and stores coordinates. The network lives in `apply_action`
only; `view_data` serves the cache. Stdlib only. The card draws the tiles itself as plain images (widgets/map/widget.js).
"""
from __future__ import annotations

import hashlib
import logging
import json
import re
import time
import urllib.parse

from .. import store
from . import navigation, places, travel, sheet as _sheet
from .. import access as _access            # the network: only the hosts the manifest declares, reported

logger = logging.getLogger(__name__)
WID = "map"
_UA = "zaelar-personal-agent/1.0 (+https://zaelar.com)"
# One provider may use the action's whole budget (the widget pool's 8 s, less a margin): each call opens a new TLS
# connection, and its handshake in a busy engine was measured at 3.6–6.5 s while the same host answers a shell in 0.2 s.
_TIMEOUT_S = 7.0
_MAX_PLACES = 12


def _seed() -> dict:
    return {"title": "", "places": [], "selected": 0, "updated": 0.0, "misses": []}


def _load() -> dict:            # `muted`: the route's voice is HIS setting, kept across trips (a trip's own, before)
    kept = store.load(WID, {})
    return {**_seed(), "mode": "driving", "origin": None, "saved": [], "providers": [], "providers_checked_at": 0.0,
            **kept, "muted": bool(kept.get("muted") or (kept.get("guidance") or {}).get("muted"))}


_MIN_CALL_S = 0.4          # below this there is no point asking: the answer cannot arrive in time


def _get(url: str, timeout: float = _TIMEOUT_S):
    got = _access.of(WID).fetch(url, headers={"User-Agent": _UA, "Accept": "application/json"}, timeout=timeout)
    if got["status"] >= 400:
        raise OSError(f"HTTP {got['status']}")
    return json.loads(got["text"])


def _geocode(query: str, deadline: float | None = None) -> dict | None:
    """Cap every provider at the remaining budget. A check only between places let one place
    started with a second to spare run ten, exceeding the pool's eight seconds (V2-773). None answered: Unreachable."""
    q, heard = " ".join(str(query or "").split())[:200], None     # None: none asked; False: asked, none answered
    if not q or "://" in q:
        return None
    for provider, lookup, interval in travel.GEOCODERS:
        left = _TIMEOUT_S if deadline is None else min(_TIMEOUT_S, deadline - time.time())
        if left < _MIN_CALL_S:
            break
        if not travel.take_turn(provider, interval):
            continue
        try:
            if hit := lookup(q, left, _get):
                return hit
            heard = True                         # one answered: an empty answer is «no such place»
        except navigation.INVALID + (AttributeError, OverflowError) as exc:
            heard = bool(heard)
            logger.debug(f"map: {provider} unavailable ({type(exc).__name__})")
    if heard is False:
        raise navigation.Unreachable("no place service answered")
    return None


def place_id(p: dict) -> str:
    """A saved pin follows its source through edits. Temporary pins retain their original identity."""
    if p.get("savedId"):
        return "pl-" + p["savedId"]
    key = f"{p.get('name') or ''}|{p.get('address') or ''}".strip().lower()
    return "pl-" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:10]


def _clean(raw) -> dict | None:
    if isinstance(raw, str):
        raw = {"name": raw}
    if not isinstance(raw, dict):
        return None
    name = str(raw.get("name") or raw.get("title") or raw.get("label") or "").strip()[:120]
    addr = str(raw.get("address") or raw.get("location") or raw.get("where") or "").strip()[:200]
    if not name and not addr:
        return None
    out = {"name": name or addr, "address": addr, "note": str(raw.get("note") or raw.get("why") or "").strip()[:160],
           "url": str(raw.get("url") or raw.get("link") or "").strip()[:500]}
    if any(k in raw for k in ("lat", "lng", "lon")):
        try:
            out["lat"], out["lon"] = navigation.coordinates(raw.get("lat"), raw.get("lon", raw.get("lng")))
        except navigation.INVALID + (OverflowError,):
            return None
    return out


def _places_in(payload: dict) -> list:
    raw = payload.get("places") or []      # one vocabulary: what its manifest declares (`fills`)
    if isinstance(raw, (str, dict)):
        raw = [raw]
    return [p for p in (_clean(r) for r in raw) if p][:_MAX_PLACES]


def _queries(p: dict, near: str) -> list[str]:
    """The ways to ask for one place, most specific first. A description the caller composed can be what sinks it
    (full27 W1: «Mount Baldy, San Gabriel Mountains, CA» found nothing, «Mount Baldy» alone was found), so the
    place's own name — the first part of what was said — is asked too, with and without the region at the end."""
    full = ", ".join(x for x in (p["name"], p["address"] or near) if x)
    parts = [x.strip() for x in (p["name"] or "").split(",") if x.strip()]
    head = parts[0] if parts else ""
    region = parts[-1] if len(parts) > 1 else (near or "")
    out = [full, p["address"], f"{head}, {region}" if head and region else "", head]
    seen, uniq = set(), []
    for q in out:
        if q and q not in seen:
            seen.add(q)
            uniq.append(q)
    return uniq


def _pin_hit(query: str, deadline: float):
    """A pin's lookup: a service that did not answer is a place not pinned this time, said in `misses`."""
    try:
        return _geocode(query, deadline)
    except navigation.Unreachable as exc:
        logger.debug(f"map: {exc}")
        return {}


def _first_hit(queries: list[str], deadline: float):
    """Ask every way at once, keep the most specific answer that came back — sequentially, three slow tries of ~3 s
    each would not fit the widget pool's deadline."""
    from concurrent.futures import ThreadPoolExecutor
    if not queries:
        return None
    with ThreadPoolExecutor(max_workers=len(queries)) as pool:
        hits = list(pool.map(lambda q: _pin_hit(q, deadline), queries))
    return next((h for h in hits if h), None)


def _locate(places: list, near: str, deadline: float) -> tuple[list, list]:
    """Geocode what has no coordinates, within the time left. Returns (placed, missed names), in the order said.

    The places are asked for AT ONCE (demo pass 2026-09-28, W1): one after the other, Photon's ~2 s per place
    spent the whole deadline on the first and «Mount Baldy» and «the Getty» came back missed — the map showed one
    pin and «highlight the second one» had no second one."""
    from concurrent.futures import ThreadPoolExecutor

    def one(p):
        if "lat" in p:
            return p
        if time.time() > deadline:
            return None
        try:
            pair = navigation.coordinate_pair(p.get("address") or p["name"])
        except ValueError:
            return None
        if pair:
            return {**p, "lat": pair[0], "lon": pair[1]}
        hit = _first_hit(_queries(p, near), deadline)
        if not hit:
            return None
        return {**p, "lat": hit["lat"], "lon": hit["lon"], "address": p["address"] or hit["found"]}
    with ThreadPoolExecutor(max_workers=max(1, min(len(places), 6))) as pool:
        got = list(pool.map(one, places))
    placed = [g for g in got if g]
    missed = [p["name"] for p, g in zip(places, got) if not g]
    return placed, missed


def _his_area() -> dict | None:
    """Where the empty map opens (V2-877 #8): the area a screen of his reported (`here`, already rounded to ~1 km by
    the engine), else nothing — the world. Never a place of ours. Read-only; a card never fails on the state."""
    try:
        from memory import api as memory
        here = (memory.state() or {}).get("here")
    except Exception as e:  # noqa: BLE001 — the state unread: the world
        logger.debug(f"map: his area unread — {type(e).__name__}: {e}")
        return None
    if isinstance(here, dict) and isinstance(here.get("lat"), (int, float)) and isinstance(here.get("lon"), (int, float)):
        return {"lat": round(float(here["lat"]), 2), "lon": round(float(here["lon"]), 2)}
    return None


def view_data(q: str = "") -> dict:
    try:
        db = _load()
        empty = not (db.get("places") or db.get("guidance"))
        return {**db, "places": places.pins(db, place_id), "empty": empty,
                **({"area": _his_area()} if empty else {})}
    except Exception as e:  # noqa: BLE001 — never raise from the hot path
        return {**_seed(), "error": str(e)[:160]}


def prompt_digest() -> str:
    try:
        db = _load()
        if db.get("guidance"):
            g = db["guidance"]
            how = "Check report.navigation for GPS progress" if db["mode"] == "driving" else "External directions only"
            return f"{db['mode']} to {g['name']}. {how}."
        ps = db.get("places") or []
        if not ps:
            return ""
        rows = "; ".join(f"{i + 1}. {p['name']}" + (f" ({p['address']})" if p.get("address") else "")
                         for i, p in enumerate(ps))
        return f"Map on screen{(' — ' + db['title']) if db.get('title') else ''}: {rows}."
    except Exception:  # noqa: BLE001
        return ""


def ref_index() -> list:
    """Voice-referenceable rows — «the second one», «the observatory» — in the shape `widgets/refs` reads
    (V2-773 demo, W2): the pins in their numbered order, keyed by the place's id, the number on the map as `no`."""
    try:
        db = _load()
        pins = [{"id": place_id(p), "label": p["name"], "field": "placeId", "no": i + 1,
                 "hint": p.get("address") or ""} for i, p in enumerate(db["places"])]
        return pins + [{"id": p["placeId"], "label": p["name"], "field": "placeId",
                        "also": p["aliases"], "hint": "saved place"} for p in db["saved"]]
    except Exception:  # noqa: BLE001
        return []


def _numbered(db: dict) -> list:      # each pin's number, name and id: a caller with no screen selects by the id
    return [f"{i + 1}. {p['name']} (placeId {place_id(p)})" for i, p in enumerate(db.get("places") or [])]


def _stamp(prev) -> float:
    """A fresh `updated` that always MOVES — the `done_when` of show/add reads `updated changed`, and two
    calls inside the same second must not read as «nothing happened»."""
    try:
        before = float(prev or 0)
    except (TypeError, ValueError):
        before = 0.0
    return round(max(time.time(), before + 0.001), 3)


#: Sources a caller may NAME for the links of a call (principle 4: a preference for that call only). The map
#: itself is always drawn from OpenStreetMap; a named source only adds its own link per place to the result.
_LINK_SOURCES = {"google": "https://www.google.com/maps/search/?api=1&query="}


def _source_links(source, places: list) -> list | None:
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


def _location_on() -> bool:       # his switch (`privacy.location`), read here before any fix leaves for a router
    from config import privacy
    return privacy.location()


def _asking_screen(p: dict) -> str:    # the one that tapped (it names itself), else the screen of the turn running
    from voice import screens
    return str(p.get("dev") or screens.current() or "")[:80]


def _announce(db: dict, p: dict) -> dict:    # the guiding screen's next turn, by the out-of-turn mouth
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


def _voice(db: dict, muted: bool) -> dict:    # the route's own voice, HIS setting for every trip; the route keeps guiding
    db["muted"] = muted
    (db.get("guidance") or {}).pop("muted", None)
    db["updated"] = _stamp(db.get("updated"))
    store.save(WID, db)
    if muted:
        __import__("widgets.late_report", fromlist=["_"]).retract(WID)   # a turn already waiting no longer stands
    return {"ok": True, "muted": muted, **({"status": "the route's turns are silent from now on, on every trip, a turn "
            "already waiting included: say none of them; the route keeps guiding on screen"} if muted else {})}


def _turn_now(db: dict) -> dict:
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


def _not_reached(exc: Exception) -> dict:
    """A destination not reached, said as its state (`say`): which place, a service down, or no such place."""
    if isinstance(exc, navigation.Ambiguous):
        return {"ok": False, "error": "ambiguous_destination", "options": list(exc.args),
                "say": "widgets.map.say_ambiguous", "say_args": {"options": " · ".join(exc.args)}}
    if isinstance(exc, navigation.Unreachable):
        return {"ok": False, "error": "places_unreachable", "say": "widgets.map.say_unreachable"}
    return {"ok": False, "error": "unknown_place", "say": "widgets.map.say_unknown_place"}


def apply_action(action: str, payload: dict = None) -> dict:
    """Every act, and the ONE place that sees the trip change: one that ended (stop, clear) or was replaced (destination,
    mode, origin) withdraws its turns still waiting; the same trip kept (repeated, another screen) withdraws nothing."""
    trip = lambda: str((store.load(WID, {}).get("guidance") or {}).get("trip") or "")   # noqa: E731
    was = trip()
    try:
        return _apply(action, payload)
    finally:
        if was and was != trip():
            __import__("widgets.late_report", fromlist=["_"]).retract(WID)   # the card reports the contrary of its tell


def _apply(action: str, payload: dict = None) -> dict:
    p = payload or {}
    db = _load()
    deadline = time.time() + _TIMEOUT_S
    def locate(value):
        return navigation.destination(value, _access.of(WID).fetch, _geocode, deadline)

    try:
        receipt = places.change(action, db, p, place_id, locate, _get, _stamp, screen=_asking_screen(p))
    except places.Refusal as exc:
        return {"ok": False, "error": str(exc)}
    except navigation.INVALID + (OverflowError,) as exc:
        return _not_reached(exc)
    if receipt is not None:
        if action != "resolve_place":
            store.save(WID, db)
        if action == "navigate" and receipt.get("mode") == "driving" and not _location_on():
            receipt["status"] = "location_off — his location switch is off, so no position leaves the screen"
        return {"ok": True, **receipt}
    if action == "directions":               # each calculation is its own route id, whichever screen asks
        target = db.get("guidance")
        if not target or target["trip"] != p.get("trip") or target.get("mode", "driving") != "driving":
            return {"ok": False, "error": "No matching trip"}
        if not _location_on():          # his switch is checked here, before a fix reaches any router
            return {"ok": False, "error": "location_off"}
        try:
            return {**navigation.route(p.get("origin"), target, _get), "route": f"{time.time_ns():x}"}
        except navigation.INVALID as exc:    # a router that answered «no route» is not one that never answered
            return {"ok": False, "error": "no_route" if isinstance(exc, (ValueError, KeyError, IndexError))
                    else "router_unreachable"}
    if action in ("announce", "mute_guidance", "unmute_guidance"):   # the route's turns: said (a late screen's refused)
        return _announce(db, p) if action == "announce" else _voice(db, action == "mute_guidance")   # or silenced
    if action == "stop_navigation":
        if p.get("trip") and (db.get("guidance") or {}).get("trip") != p["trip"]:
            return {"ok": False, "error": "Trip changed"}
        db.pop("guidance", None)
        db["updated"] = _stamp(db.get("updated"))
        store.save(WID, db)
        return {"ok": True}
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
            incoming = [_sheet.as_place(r) for r in got][:_MAX_PLACES]
            extra = {"from_sheet": src["title"] or "results", "unknown_rows": unknown,
                     "rows_not_pinned": max(0, len(got) - _MAX_PLACES)}
        else:
            incoming = _places_in(p)
            if not incoming:
                return {"ok": False, "error": "no places arrived — send 'places' as a list of {name, address} "
                                              "(the address can be just the city: «Griffith Observatory, Los Angeles»), "
                                              "or 'rows' for places on the results sheet"}
            incoming, refused = _sheet.judge_free(incoming, sheet)
            for row in incoming:
                if not row.get("address") and "lat" not in row:
                    if held := places.named(db["saved"], row["name"]):
                        row.update(places.saved_pin(held))
            if not incoming:
                return _sheet.refusal(sheet, refused)
            extra = {"refused": refused} if refused else {}
        near = str(p.get("near") or p.get("city") or "").strip()
        placed, missed = _locate(incoming, near, deadline)
        if not placed:
            return {"ok": False, "error": f"I could not find any of those on the map ({', '.join(missed)}) — "
                                          "send an address or the city with each name"}
        base = [] if action == "show" else list(db.get("places") or [])
        db["places"] = (base + placed)[:_MAX_PLACES]
        if action == "show":
            db["title"] = str(p.get("title") or p.get("query") or "").strip()[:80]
            db["selected"] = 0
        db["misses"], db["updated"] = missed, _stamp(db.get("updated"))
        store.save(WID, db)
        out = {"ok": True, "places": _numbered(db), "not_found": missed, **{k: v for k, v in extra.items() if v}}
        links = _source_links(p.get("source"), db["places"])
        if links is not None:
            out["links"] = links
        return out
    if action == "select":
        ps = db.get("places") or []
        want = str(p.get("placeId") or "").strip()      # its id; a number or name is `ref_index`'s alias for it
        saved = next((r for r in db["saved"] if r["placeId"] == want), None)
        if saved:
            pin = places.saved_pin(saved)
            want = place_id(pin)
            if not any(place_id(row) == want for row in ps):
                if len(ps) >= _MAX_PLACES:
                    return {"ok": False, "error": "pin_limit"}
                db["places"] = ps = ps + [pin]
                db["updated"] = _stamp(db["updated"])
        idx = next((i + 1 for i, x in enumerate(ps) if want and place_id(x) == want), None)
        if idx is None:
            return {"ok": False, "error": "which one? pass its placeId (the map's places give it)",
                    "places": _numbered(db)}
        db["selected"] = idx
        store.save(WID, db)
        sel = ps[idx - 1]
        return {"ok": True, "selected": idx, "name": sel["name"], "address": sel.get("address", ""),
                "url": sel.get("url", "")}
    if action == "clear":                   # the pins only: ending the trip is stop_navigation's, never this
        db.update({**_seed(), "updated": _stamp(db.get("updated"))})
        store.save(WID, db)
        return {"ok": True}
    if action == "repeat_turn":             # he asked: the turn the panel shows, heard even with the route's voice off
        return _turn_now(db)
    return {"ok": False, "error": f"unknown action '{action}'"}
