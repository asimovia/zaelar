"""What each cycling action does, one function per action; `data.ACTIONS` maps the manifest's names to them.

Every module-level name of `data` is read through the alias (`_d.<name>`), so a patch on `data` governs every call.
"""
from __future__ import annotations

import logging
import time

from . import bikes as BK
from . import engine as E
from . import trackstats as TS
from . import segments as SG
from . import ghost as G
from . import names as NM
from . import recorder as R
from . import ride_edit as RE
from . import tracks as T
from .ride_page import age as _age

_log = logging.getLogger(__name__)

_NAME_MAX = 60


def _now() -> float:
    return time.time() * 1000


def _ui(db: dict, view: str, ride=None, segment=None, part=None) -> None:
    ui = db.setdefault("ui", {"n": 0})
    ui.update(view=view, ride=ride, segment=segment, part=part, n=int(ui.get("n") or 0) + 1)


def _int_or_none(x):
    try:
        v = int(float(x))
        return v if v > 0 else None
    except (TypeError, ValueError) as e:
        _log.debug("cycling.actions: %s", e)   # said, never silent
        return None


# ── The ride: start, pause, resume, save, discard, and the screen that records it ───────────────────────────────

ZONES = [f"z{n}" for n in range(1, 6)]   # the five presets of `engine.default_hr_zones`


def zone_key(v) -> str:
    """The one reader of a zone preset, for `start` and `set_zone`: «z3», «Z3» or its bare number 3 is z3; anything else
    is given back as said, and the act refuses it naming the zones — never a ride started on another zone in silence."""
    s = str(v if v is not None else "").strip().lower()
    return f"z{s}" if s.isdigit() else s


def a_start(action: str, p: dict) -> dict:
    db = _d._load()
    cur = db.get("current")
    requested = any(p.get(key) not in (None, "") for key in ("bike", "kind"))
    bike = BK.resolve(db, p.get("bike"), p.get("kind")) if requested else BK.in_use(db)
    if requested and bike is None:
        return BK.bike_not_found(db)
    if db.get("status") == "running" and cur:                    # one ride at a time: start never answers for a clock it leaves off
        if cur.get("held"):
            return {"ok": False, "error": "the ride is held: its choice is save, discard or continue (resume)", "held": True}
        return {**(a_resume(action, p) if R.is_paused(cur) else {"already": True}), "ok": True, "status": "running", "ride": cur["id"]}
    z = _d.zones(db)
    zmin, zmax = _int_or_none(p.get("hr_zone_min")) or z["min"], _int_or_none(p.get("hr_zone_max")) or z["max"]
    preset = zone_key(p.get("zone"))
    if preset:
        if not isinstance(z["defaults"].get(preset), dict):
            return {"ok": False, "error": f"unknown zone '{p.get('zone')}'", "zones": ZONES}
        zmin, zmax = z["defaults"][preset]["min"] or None, z["defaults"][preset]["max"]
    if bike:
        BK.pref(db)["current"] = bike["id"]                      # the bike he rides is the one in use from now on
    now = _now()
    rid = SG._next_id(db, "session")
    cur = R.new_ride(rid, now, zmin, zmax, auto_pause=BK.pref(db)["auto_pause"])
    cur["bike_id"] = bike["id"] if bike else None
    db["current"], db["status"] = cur, "running"
    db.setdefault("sessions", []).append({
        "id": rid, "started_at": cur["started_at"], "ended_at": None, "status": "active", "duration_sec": None,
        "distance_km": None, "moving_sec": None, "avg_speed_kmh": None, "max_speed_kmh": None, "avg_hr": None, "max_hr": None,
        "elevation_gain_m": None, "hr_zone_min": zmin, "hr_zone_max": zmax, "notes": None,
        "name": (str(p.get("name") or "").strip()[:_NAME_MAX] or None), "weather_temp_c": None, "locality": None,
        "start_lat": None, "start_lng": None, "bike_id": cur["bike_id"]})
    _ui(db, "recording", ride=rid)
    _d._save(db)
    return {"ok": True, "status": "running", "ride": rid, "countdown_s": R.COUNTDOWN_S, "zone": [zmin, zmax],
            "bike": bike}


def _recording(p):
    """Check the screen's ride against the same snapshot the control will change."""
    db = _d._load()
    cur = db.get("current")
    if "recording" in p and (not cur or type(p["recording"]) is not int or p["recording"] != cur["id"]):
        raise ValueError("recording changed")
    return db, cur


def a_pause(action: str, p: dict) -> dict:
    db, cur = _recording(p)
    if not cur:
        return {"ok": False, "error": "no ride is being recorded"}
    if R.is_paused(cur):
        R.claim_pause(cur)
        _d._save(db)
        return {"ok": True, "paused": True, "already": True}
    cur.setdefault("pauses", []).append([_now(), None])
    _d._save(db)
    return {"ok": True, "paused": True}


def a_resume(action: str, p: dict) -> dict:
    """The clock back on — from a pause, and from the held ride's choice (its «Continue»)."""
    db, cur = _recording(p)
    if not cur:
        return {"ok": False, "error": "no ride is being recorded"}
    cur.pop("save_request", None)
    held = bool(cur.pop("held", None))
    if not R.is_paused(cur):
        _d._save(db)
        return {"ok": True, "paused": False, "held": False, "already": not held}
    cur["pauses"][-1][1] = _now()
    _d._save(db)
    return {"ok": True, "paused": False, "held": False}


def _derive(db: dict, sess: dict) -> dict:
    """A saved ride's figures, laps and segment times, from its timeline and trackpoints: the save and a trim run
    this, and nothing else works them out."""
    tps = T.load(sess["id"])
    st = TS.compute_session_stats(tps) or {}
    sec, km = E.moving(tps, sess["timeline"])
    fig = R.figures(sess["timeline"], tps, E.jround(sec), km)
    laps, fig["distance_km"] = fig.pop("laps"), E.jround(fig["distance_km"], 3)
    sess.update(started_at=E.iso(sess["timeline"]["started_ms"]), ended_at=E.iso(sess["timeline"]["ended_ms"]), **fig,
                avg_hr=st.get("avg_hr"), max_hr=st.get("max_hr"),
                elevation_gain_m=st.get("elevation_gain_m"))
    if laps:
        sess["laps"] = laps
    else:
        sess.pop("laps", None)
    return SG.process_session_segments(db, sess["id"], T.load)


def a_lap(action: str, p: dict) -> dict:
    """Close the lap running now (a mark in time; its figures are worked out at the save)."""
    db, cur = _recording(p)
    if not cur:
        return {"ok": False, "error": "no ride is being recorded"}
    n = R.lap(cur, max(_now(), cur["started_ms"]))
    _d._save(db)
    return {"ok": True, "lap": n, "next": n + 1}


def a_claim(action: str, p: dict) -> dict:
    db = _d._load()
    cur, owner = db.get("current"), str(p.get("owner") or "")[:64]
    if not cur or not owner:
        return {"ok": False, "error": "no ride to claim" if not cur else "owner is required"}
    if cur.get("owner") and cur["owner"] != owner:
        return {"ok": False, "owned_by_another_screen": True}
    st = p.get("strap")                      # the strap chosen on the recording phone, or none (every claim says it)
    strap = {"name": str(st.get("name") or "")[:60]} if isinstance(st, dict) else None
    final_batch = p.get("final_batch") is True
    if not cur.get("owner") or cur.get("strap") != strap or cur.get("final_batch") != final_batch:
        cur["final_batch"] = final_batch
        cur["owner"], cur["strap"] = owner, strap
        _d._save(db)
    return {"ok": True, "owner": owner, "countdown_until_ms": cur["countdown_until_ms"]}


def a_samples(action: str, p: dict) -> dict:
    db = _d._load()
    cur = db.get("current")
    if not cur:
        return {"ok": False, "error": "no ride is being recorded", "ride_over": True}
    if cur.get("owner") != str(p.get("owner") or ""):
        return {"ok": False, "owned_by_another_screen": True}
    samples = p.get("samples") or []
    if len(samples) > R.BATCH_MAX:                      # taken whole or not at all: the screen sends it in pieces
        return {"ok": False, "too_many": True, "max": R.BATCH_MAX, "taken": 0}
    batch = [s for s in samples if R.readable(s)]      # one unreadable sample is skipped and counted, never the batch
    kind = BK.compare_kind(db)                          # «only the same kind»: the ghost races that kind's PR
    paths = G.aside("pr_paths", lambda: G.pr_paths(db, cur, kind), {}, cur["id"])
    taken, tps = R.take(cur, batch, BK.segments_for(db, kind), paths)
    T.append(cur["id"], tps)
    if tps and "moving_km" not in cur:                  # a ride started by a build before the count: once, from its track
        cur["moving_s"], cur["moving_km"] = E.moving(T.load(cur["id"]), cur)
    elif tps:                                           # the live moving time and km: its new steps, as the save counts
        sec, km = E.moving(([cur["last_tp"]] if cur.get("last_tp") else []) + tps, cur)
        cur["moving_s"], cur["moving_km"] = cur["moving_s"] + sec, cur["moving_km"] + km
        cur["last_tp"] = {k: tps[-1].get(k) for k in ("ts", "lat", "lng", "speed_kmh")}
    sess = SG.get_session(db, cur["id"])
    if sess and sess.get("start_lat") is None and cur.get("start_lat") is not None:
        sess["start_lat"], sess["start_lng"] = cur["start_lat"], cur["start_lng"]
    _d._save(db)
    return {"ok": True, "taken": taken, "kept": len(tps), **({"skipped": len(samples) - len(batch)} if len(batch) < len(samples) else {})}


# ── Zones, screens ───────────────────────────────────────────────────────────────────────────────────────────────

def a_set_zone(action: str, p: dict) -> dict:
    db = _d._load()
    z = db.setdefault("zone", {"min": None, "max": None, "age": None})
    if p.get("age") is not None:
        age = _int_or_none(p.get("age"))
        if not age or not 8 <= age <= 100:
            return {"ok": False, "error": "age must be between 8 and 100"}
        z["age"] = age
    d = E.default_hr_zones(_age(db))
    preset = zone_key(p.get("zone"))
    if preset:
        if not isinstance(d.get(preset), dict):
            return {"ok": False, "error": f"unknown zone '{p.get('zone')}'", "zones": ZONES}
        z["min"], z["max"] = d[preset]["min"] or None, d[preset]["max"]
    if p.get("min") is not None or p.get("max") is not None:
        lo, hi = _int_or_none(p.get("min")) or z.get("min"), _int_or_none(p.get("max")) or z.get("max")
        if not lo or not hi or not 40 <= lo < hi <= 230:
            return {"ok": False, "error": "a zone is two heart rates, low < high, between 40 and 230"}
        z["min"], z["max"] = lo, hi
    cur = db.get("current")
    if cur and (preset or p.get("min") is not None or p.get("max") is not None):
        cur["hr_zone_min"], cur["hr_zone_max"] = z["min"], z["max"]
    _d._save(db)
    zz = _d.zones(db)
    return {"ok": True, "zone": [zz["min"], zz["max"]], "age": zz["age"], "hr_max": zz["defaults"]["hr_max"]}


def view_of(db: dict, p: dict) -> str:
    """The screen a `show` call opens: the one it names, else the row it names, else — with a ride on — the live
    ride's page its `part` names, else Home. Its door and its end state (`told.spec_call`) read this one answer."""
    from .told import PARTS                                   # read at call time: told.py reads data, which reads us
    live, view = db.get("status") == "running", str(p.get("view") or "").lower()
    part = str(p.get("part") or "").lower()
    if view == "recording" or not view and live and part in PARTS["recording"]:   # an old link: the live page it names
        return part if part in PARTS["recording"] else "data"
    return view or ("ride" if p.get("ride") else "segment" if p.get("segment") else "menu")


def a_show(action: str, p: dict) -> dict:
    db = _d._load()
    from .told import PARTS                                   # read at call time: told.py reads data, which reads us
    view = view_of(db, p)
    if view not in _d.views():
        return {"ok": False, "error": f"unknown view '{view}'", "views": _d.views()}
    ride = seg = None
    raced = None
    live_page = view in PARTS["recording"]                   # a live page is its own view; the card keeps it as a part
    if live_page and str(p.get("segment") or "").strip():    # the Ghost page ON a segment: honour or refuse
        if view != "ghost":
            return {"ok": False, "error": "segment_on_a_live_page", "message": "a segment is an address of the Ghost "
                    "page (view ghost: the ghost races it) or of its own page (view segment), not of this one"}
        from . import segment_actions as SA
        raced = SA.race(db, p.get("segment"))
        if not raced.get("ok"):
            return raced
    if view in ("ride", "segment"):                 # the page of ONE row: the row it names (a ride: the last one)
        s = _d.resolve_ride(db, p.get("ride") or "last") if view == "ride" else _d.resolve_segment(db, p.get("segment"))
        if not s:
            return {"ok": False, "error": view + "_not_found"}
        ride, seg = (s["id"], None) if view == "ride" else (None, s["id"])
    part = view if live_page else str(p.get("part") or "").strip().lower() or None   # a screen's own page (Stats: the period)
    if db.get("status") != "running" and (live_page or view == "menu" and part in PARTS["recording"]):
        if str(p.get("view") or "").lower() == "recording" and not p.get("part"):   # an old link to the mode: Home
            view, live_page, part = "menu", False, None
        else:                                               # a live page with no ride: say so, not «no such page»
            return {"ok": False, "error": "no_ride", "message": "no ride is being recorded: its live pages exist only during one"}
    if part and not live_page and part not in PARTS.get(view, ()):
        return {"ok": False, "error": "unknown_part", "view": view, "parts": list(PARTS.get(view, ()))}
    _ui(db, "recording" if live_page else view, ride=ride, segment=seg, part=part)
    _d._save(db)
    out = {"ok": True, "view": view, "ride": ride, "segment": seg, "part": None if live_page else part}
    if view == "ghost":           # the Ghost page answers with the one the ghost races
        from . import segment_actions as SA
        out["ghost"] = SA.racing(db) or "not inside a segment now"
    return out


@NM.on_row("ride")
def a_ride_detail(db: dict, s: dict, p: dict) -> dict:
    return {"ok": True, **_d.ride_detail(db, s)}


@NM.on_row("segment")
def a_segment_detail(db: dict, s: dict, p: dict) -> dict:
    from . import segment_page as SP
    return {"ok": True, **SP.detail(db, s)}


# ── Rides: rename, delete ────────────────────────────────────────────────────────────────────────────────────────

@NM.on_row("ride")
def a_rename_ride(db: dict, s: dict, p: dict) -> dict:
    s["name"] = str(p.get("name") or "").strip()[:_NAME_MAX] or None
    _d._save(db)
    return {"ok": True, "ride": s["id"], "name": s["name"]}


def _drop_ride(db: dict, rid) -> None:
    SG.drop_session_attempts(db, rid)       # a deleted ride's time no longer stands as a PR
    db["sessions"] = [s for s in db.get("sessions") or [] if s.get("id") != rid]
    T.delete(rid)


@NM.on_row("ride")
def a_delete_ride(db: dict, s: dict, p: dict) -> dict:
    if (db.get("current") or {}).get("id") == s["id"]:
        return {"ok": False, "error": "this ride is being recorded: discard it instead"}
    _drop_ride(db, s["id"])
    ui = db.get("ui") or {}
    if ui.get("ride") == s["id"]:
        _ui(db, "history")
    _d._save(db)
    return {"ok": True, "deleted": s["id"]}


@NM.on_row("ride")
def a_trim_ride(db: dict, s: dict, p: dict) -> dict:
    """Keep a stretch of a saved ride (`from_s`/`to_s` on its clock, or `still`: from where he starts moving to where
    he stops); its figures and segment times follow."""
    if p.get("still") in (True, "true", 1):
        if any(p.get(k) not in (None, "") for k in ("from_s", "to_s")):
            return {"ok": False, "error": "still_or_stretch", "how": "still: true cuts the standing ends; from_s/to_s "
                    "keep a stretch he names; one or the other, never both"}
        res = RE.trim(db, s, None, None, _derive, still=True)
        if res.get("ok"):
            _d._save(db)
        return res
    try:
        frm, to = (None if p.get(k) in (None, "") else float(p[k]) for k in ("from_s", "to_s"))
    except (TypeError, ValueError):
        return {"ok": False, "error": "bad_stretch", "how": RE.SAY}
    res = RE.trim(db, s, frm, to, _derive)
    if res.get("ok"):
        _d._save(db)
    elif res["error"] in ("nothing_to_cut", "too_short"):
        res["how"] = RE.SAY                    # a refusal about the stretch says how it is given
    return res


@NM.on_row("ride")
def a_restore_ride(db: dict, s: dict, p: dict) -> dict:
    """Undo every trim of a saved ride: its original track and timeline back, its figures and segment times follow."""
    res = RE.restore(db, s, _derive)
    if res.get("ok"):
        _d._save(db)
    return res


@NM.on_row("ride")
def a_ride_gpx(db: dict, s: dict, p: dict) -> dict:
    name = s.get("name") or str(s.get("started_at") or "")[:10]
    return {"ok": True, "name": name, "gpx": RE.gpx(s, name)}


# Imported LAST, after every handler exists: `data` imports these handlers back for its table, so either module can be
# imported first without meeting the other half-built (a circular import, `test_every_live_module_imports`).
from . import data as _d  # noqa: E402
