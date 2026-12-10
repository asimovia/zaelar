"""What each cycling action does, one function per action; `data.ACTIONS` maps the manifest's names to them.

Every module-level name of `data` is read through the alias (`_d.<name>`), so a patch on `data` governs every call.
"""
from __future__ import annotations

import logging
import time

from . import bikes as BK
from . import engine as E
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
    if db.get("status") == "running" and cur:
        return {"ok": True, "already": True, "status": "running", "ride": cur["id"]}
    z = _d.zones(db)
    zmin, zmax = _int_or_none(p.get("hr_zone_min")) or z["min"], _int_or_none(p.get("hr_zone_max")) or z["max"]
    preset = zone_key(p.get("zone"))
    if preset:
        if not isinstance(z["defaults"].get(preset), dict):
            return {"ok": False, "error": f"unknown zone '{p.get('zone')}'", "zones": ZONES}
        zmin, zmax = z["defaults"][preset]["min"] or None, z["defaults"][preset]["max"]
    bike = BK.resolve(db, p.get("bike"), p.get("kind")) if (p.get("bike") or p.get("kind")) else BK.in_use(db)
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


def a_pause(action: str, p: dict) -> dict:
    db = _d._load()
    cur = db.get("current")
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
    db = _d._load()
    cur = db.get("current")
    if not cur:
        return {"ok": False, "error": "no ride is being recorded"}
    if not R.is_paused(cur):
        return {"ok": True, "paused": False, "already": True}
    cur["pauses"][-1][1] = _now()
    _d._save(db)
    return {"ok": True, "paused": False}


def a_stop(action: str, p: dict) -> dict:
    """SAVE the ride: close it with its summary, then run it against every segment (the source's post-production)."""
    db = _d._load()
    cur = db.get("current")
    if not cur:
        return {"ok": True, "status": "idle", "note": "no ride was being recorded"}
    now = R.end_ms(cur, _now(), str(p.get("owner") or ""))   # a batch can carry later fixes; an unfinished ride ends at its data
    if R.is_paused(cur):
        cur["pauses"][-1][1] = now
    sess = SG.get_session(db, cur["id"])
    sess.update(status="done", start_lat=cur.get("start_lat"), start_lng=cur.get("start_lng"),
                timeline=R.timeline(cur, now))       # written once, at the save: never a per-batch figure
    res = _derive(db, sess)
    db["current"], db["status"] = None, "idle"
    _ui(db, "history")
    _d._save(db)                                     # the ride is saved FIRST: nothing after this can undo the save
    still, cut = _cut_still(cur["id"])
    res, sess = cut or res, SG.get_session(_d._load(), cur["id"]) or sess
    prs = sum(1 for x in res["passes"] if x.get("isPr"))
    return {"ok": True, "status": "idle", "ride": cur["id"], "summary": _d.ride_summary(sess),
            "segments_passed": len(res["passes"]), "prs": prs,
            "passes": [{"segment": x["segment_name"], "time_sec": x["time_sec"], "pr": x["isPr"]} for x in res["passes"]],
            **({"still_cut": still} if still else {})}


def _cut_still(rid) -> tuple[dict | None, dict | None]:
    """A saved ride's still ends, cut by itself with no question (§12.10): the cut IS a trim, so restore_ride gives
    them back. It runs after the save and never undoes it: a cut that fails leaves the ride saved, uncut, and says so."""
    db, got = _d._load(), {}
    sess = SG.get_session(db, rid)
    try:
        r = RE.trim(db, sess, None, None, lambda d, s: got.update(_derive(d, s)) or got, still=True)
    except Exception as e:  # noqa: BLE001 — said in the result and the log; the saved ride stays as it was saved
        _log.warning(f"cycling: the still ends of ride {rid} were not cut: {e!r}")
        if T.has_original(rid) and not (sess or {}).get("timeline_orig"):
            T.restore_original(rid)                  # a track rewritten before the failure goes back
        return {"error": "not_cut", "note": "the ride is saved as recorded; its standing ends were not cut"}, None
    if not r.get("ok"):
        return None, None
    _d._save(db)
    return {**r["still_cut"], "undo": "restore_ride"}, got


def _derive(db: dict, sess: dict) -> dict:
    """A saved ride's figures, laps and segment times, from its timeline and trackpoints: the save and a trim run
    this, and nothing else works them out."""
    tps = T.load(sess["id"])
    st = E.compute_session_stats(tps) or {}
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
    db = _d._load()
    cur = db.get("current")
    if not cur:
        return {"ok": False, "error": "no ride is being recorded"}
    n = R.lap(cur, max(_now(), cur["started_ms"]))
    _d._save(db)
    return {"ok": True, "lap": n, "next": n + 1}


def a_discard(action: str, p: dict) -> dict:
    """Throw the ride away: its record, its trackpoints, nothing kept."""
    db = _d._load()
    cur = db.get("current")
    if not cur:
        return {"ok": True, "status": "idle", "note": "no ride was being recorded"}
    _drop_ride(db, cur["id"])
    db["current"], db["status"] = None, "idle"
    _ui(db, "menu")
    _d._save(db)
    return {"ok": True, "status": "idle", "discarded": cur["id"]}


def a_claim(action: str, p: dict) -> dict:
    db = _d._load()
    cur, owner = db.get("current"), str(p.get("owner") or "")[:64]
    if not cur or not owner:
        return {"ok": False, "error": "no ride to claim" if not cur else "owner is required"}
    if cur.get("owner") and cur["owner"] != owner:
        return {"ok": False, "owned_by_another_screen": True}
    st = p.get("strap")                      # the strap chosen on the recording phone, or none (every claim says it)
    strap = {"name": str(st.get("name") or "")[:60]} if isinstance(st, dict) else None
    if not cur.get("owner") or cur.get("strap") != strap:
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
    live = db.get("status") == "running"
    return str(p.get("view") or "").lower() or ("ride" if p.get("ride") else "segment" if p.get("segment")
                                                else "recording" if live and str(p.get("part") or "").lower() in PARTS["recording"] else "menu")


def a_show(action: str, p: dict) -> dict:
    db = _d._load()
    from .told import PARTS                                   # read at call time: told.py reads data, which reads us
    view = view_of(db, p)
    if view not in _d.views():
        return {"ok": False, "error": f"unknown view '{view}'", "views": _d.views()}
    ride = seg = None
    if view in ("ride", "segment"):                 # the page of ONE row: the row it names (a ride: the last one)
        s = _d.resolve_ride(db, p.get("ride") or "last") if view == "ride" else _d.resolve_segment(db, p.get("segment"))
        if not s:
            return {"ok": False, "error": view + "_not_found"}
        ride, seg = (s["id"], None) if view == "ride" else (None, s["id"])
    part = str(p.get("part") or "").strip().lower() or None   # a screen's own page (Stats: the period); it says its own
    if db.get("status") != "running" and (view == "recording" or view == "menu" and part in PARTS["recording"]):
        if part in PARTS["recording"]:                      # a live page with no ride: say so, not «no such page»
            return {"ok": False, "error": "no_ride", "message": "no ride is being recorded: its live pages exist only during one"}
        view = "menu"
    if part and part not in PARTS.get(view, ()):
        return {"ok": False, "error": "unknown_part", "view": view, "parts": list(PARTS.get(view, ()))}
    _ui(db, view, ride=ride, segment=seg, part=part)
    _d._save(db)
    return {"ok": True, "view": view, "ride": ride, "segment": seg, "part": part}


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
