"""Cycling — rides with GPS and heart rate, the ghost rider, segments and their PRs (V2-901).

Ported from the person's previous app (rides, segments, the matcher, stats and splits, the live ghost) to work the
same inside the agent. One person, one store: `state.json` keeps the rides' summaries, the segments and their
attempts; each ride's trackpoints live in their own file under the app's data directory (`tracks.py`). The screen
that owns a ride reads the phone's sensors through `ctx.device().activity()` and sends batches here (`samples`);
`recorder.py` turns them into figures and trackpoints exactly as the source did on each GPS fix, `ghost.py` races
him against his earlier attempts, `engine.py` holds the maths, `net.py` the three open services (temperature,
town, road routing), `readiness.py` the «ready to ride?» lights. The handlers are one function each in
`actions.py`; `ACTIONS` below is the table the manifest's names map to.

Rules: nothing starts by itself (`start` comes from his tap or his request); one ride at a time; a batch from a
screen that does not own the ride is refused; a reading we do not have is `None`, never a zero.
"""
from __future__ import annotations

import json
import logging
import os
import time

from .. import store
from . import bikes as BK
from . import engine as E
from . import names as NM
from . import segment_page as SP
from . import segments as SG
from . import stats as ST
from . import ghost as G
from . import recorder as R
from . import rides as RD
from . import totals as TT
from . import ride_edit as RE

WID = "cycling"
DB_VERSION = 5   # 2: bikes (`bikes`, `bike_pref`) and the bike of each ride (`bike_id`); 3: moving time (`moving_sec`);
#                 4: the average over the moving steps' own km (`engine.moving`), not the ride's whole distance;
#                 5: a step the distance does not count is not moving (`engine.counted`)
log = logging.getLogger("widgets.cycling")

RIDES_IN_VIEW = 20      # the newest rides pushed with every state (each 5-s batch of a recording); the list pages the
                        # rest through `rides_page` (rides.py)
SEGMENTS_IN_READ = 40   # the segments the widget's read lists; the list pages through every one (`segments_page`)
LIVE_ROUTE_POINTS = 400


def views() -> list[str]:
    """The screens `show` may open: the ones the manifest declares the card reports (`state.report.screen`), read
    from that declaration so the two never drift. The segment editor opens only from a ride, never by name."""
    try:
        with open(os.path.join(os.path.dirname(__file__), "manifest.json"), encoding="utf-8") as f:
            typ = json.load(f)["state"]["report"]["screen"]["type"]
        return [v for v in typ.split(":", 1)[1].split("|") if v != "editor"]
    except Exception:  # noqa: BLE001 — a manifest that cannot be read still opens the menu
        return ["menu"]


def _default() -> dict:
    return {"_v": DB_VERSION, "status": "idle", "current": None, "zone": {"min": None, "max": None, "age": None},
            "sessions": [], "segments": [], "attempts": [], "next_id": {},
            "ui": {"view": "menu", "ride": None, "segment": None, "n": 0}, "readiness": None,
            "bikes": [], "bike_pref": {"current": None, "same_kind": True}}


def _migrate(db: dict, from_v) -> dict:
    """1 → 2: no bikes yet, and every ride he already has is «unassigned» (`bike_id` None) until he says which.
    2 → 3: every saved ride gets its moving time from its track by the one counting (`engine.moving`, inside its
    timeline when it has one) and its average over it; 3 → 4: the same, since the average is now the moving steps'
    km over their seconds (a ride migrated by 3 divided its whole distance, drift included); 4 → 5: the same, since a
    step the distance does not count (`engine.counted`: a jump of the fix) is not moving either. One step for every saved ride of a store stamped under 5, whatever fields it carries (an older image writing a newer store stamps it lower
    and keeps them). `_load` writes the store once right after. It never raises:
    the host's store answers a raising migration with the seed, and the next write would save that over his rides —
    so each ride is worked out inside its own guard, and one that cannot be keeps its row untouched, said."""
    base = _default()
    for k, v in base.items():
        db.setdefault(k, v)
    for sess in db.get("sessions") or []:
        if not isinstance(sess, dict):
            continue
        sess.setdefault("bike_id", None)
        if sess.get("status") == "done" and (from_v or 0) < 5:   # 3, 4 and 5 are one step: both figures from the track
            db["_migrated"] = True
            row = dict(sess)
            try:
                RE.moving(sess)
            except Exception as e:  # noqa: BLE001 — one odd ride keeps its row untouched; the others go on
                sess.clear(); sess.update(row)
                log.warning(f"cycling: ride {sess.get('id')} kept without its moving time: {e}")
    return db



def _load() -> dict:
    db = store.load(WID, _default(), version=DB_VERSION, migrate=_migrate)
    if db.pop("_migrated", None):                       # migrated on this read: written once, never parsed again
        _save(db)
    return db


def _save(db: dict) -> None:
    store.save(WID, db)




def zones(db: dict) -> dict:
    z = db.get("zone") or {}
    from .ride_page import age
    d = E.default_hr_zones(age(db))
    return {"min": z.get("min") or d["z2"]["min"], "max": z.get("max") or d["z2"]["max"], "age": age(db),
            "defaults": d}


# ── Rides, segments: what the lists show and how a spoken reference finds one ────────────────────────────────────

def ride_summary(s: dict) -> dict:
    keys = ("id", "name", "started_at", "ended_at", "status", "duration_sec", "distance_km", "avg_speed_kmh",
            "max_speed_kmh", "avg_hr", "max_hr", "elevation_gain_m", "weather_temp_c", "locality", "start_lat",
            "start_lng", "locality_tried", "temp_tried", "bike_id", "moving_sec")
    return {k: s.get(k) for k in keys}


def _ride_label(s: dict) -> str:
    day = str(s.get("started_at") or "")[:10]
    bits = [s.get("name") or "", s.get("locality") or "", day, f"{(s.get('distance_km') or 0):.1f} km"]
    return " · ".join(b for b in bits if b)


def resolve_ride(db: dict, ref) -> dict | None:
    """A ride from an id, «last», or words of its name / town / date."""
    rides = sorted(db.get("sessions") or [], key=lambda s: str(s.get("started_at")), reverse=True)
    if ref is None or ref == "":
        return None
    if isinstance(ref, (int, float)) and not isinstance(ref, bool):
        return SG.get_session(db, int(ref))
    raw = str(ref).strip()
    match = SG.get_session(db, raw)
    if match is not None:
        return match
    r = raw.lower()
    if r.isdigit():
        return SG.get_session(db, int(r))
    if r in ("last", "latest", "última", "ultima", "la última", "la ultima", "the last one", "last ride"):
        done = [s for s in rides if s.get("status") == "done"]
        return done[0] if done else (rides[0] if rides else None)
    return NM.pick(rides, ref, ride_names, "ride")


def ride_names(s: dict) -> list:
    """Every name a ride answers to — its name, its town, its day, its full label (the one a question shows, last): read
    by this widget's resolver and declared in the index the core resolves against, so the two never disagree."""
    return [s.get("name"), s.get("locality"), str(s.get("started_at") or "")[:10], _ride_label(s)]


def resolve_segment(db: dict, ref) -> dict | None:
    if ref is None or ref == "":
        return None
    if isinstance(ref, (int, float)) and not isinstance(ref, bool):
        return SG.get_segment(db, int(ref))
    r = str(ref).strip().lower()
    return (next((s for s in db.get("segments") or [] if str(s.get("id")).lower() == r), None)   # its id, either form
            or NM.pick(db.get("segments") or [], ref, lambda s: [s.get("name")], "segment"))


def ref_index() -> list[dict]:
    """The rides and segments a spoken reference can name («yesterday's ride», «the climb»)."""
    try:
        db = _load()
        out = [{"id": str(s["id"]), "label": _ride_label(s), "also": [n for n in ride_names(s)[:-1] if n], "field": "ride", "hint": "ride"}
               for s in sorted(db.get("sessions") or [], key=lambda s: str(s.get("started_at")), reverse=True)[:40]]
        out += [{"id": str(s["id"]), "label": str(s.get("name") or ""), "field": "segment", "hint": "segment"}
                for s in SP.ordered(db)]
        out += [{"id": str(b["id"]), "label": str(b.get("name") or ""), "field": "bike", "hint": b.get("kind")}
                for b in db.get("bikes") or []]
        return out
    except Exception as e:  # noqa: BLE001 — no index is no resolution, never a broken turn
        log.warning(f"cycling: ref_index failed: {e}")
        return []


# ── The view every screen gets ───────────────────────────────────────────────────────────────────────────────────

def _live(db: dict, cur: dict, now_ms: float) -> dict:
    zone = zones(db)
    zmin, zmax = cur.get("hr_zone_min") or zone["min"], cur.get("hr_zone_max") or zone["max"]
    el = R.elapsed_s(cur, now_ms)
    hr = R.hr_now(cur, now_ms)
    g = cur.get("ghost") or {}
    kind = BK.compare_kind(db)                             # «only the same kind»: rivals and PRs of that kind
    segs = {s["id"]: s for s in BK.segments_for(db, kind)}
    act = G.active(cur)
    sel = g.get("selected")
    ghost_data = G.aside("rivals", lambda: G.segment_ghost(db, sel, kind), ride=cur["id"]) if sel else None
    approach = g.get("approach")
    if approach and not ghost_data:
        ghost_data = G.aside("approach", lambda: G.segment_ghost(db, approach["id"], kind), ride=cur["id"])   # preloaded so the map has it ready, as the source did
    nearby = []
    for n in g.get("nearby") or []:
        s = segs.get(n["id"])
        if s:
            nearby.append({"id": s["id"], "name": s.get("name"), "dist_m": n["dist_m"],
                           "distance_m": s.get("distance_m"), "pr_time_sec": s.get("pr_time_sec"),
                           "start": [s["start_lat"], s["start_lng"]], "end": [s["end_lat"], s["end_lng"]],
                           "polyline": E.thin(G.polyline_for(s) or [], 100)})
    return {
        "id": cur["id"], "owner": cur.get("owner"), "created_ms": cur.get("created_ms", 0), "started_ms": cur["started_ms"],
        "countdown_until_ms": cur["countdown_until_ms"], "paused": R.is_paused(cur), "held": bool(cur.get("held")), "elapsed_s": el,
        "distance_km": E.jround(cur["distance_km"], 3), "speed_kmh": cur.get("speed") or 0,
        "avg_speed_kmh": E.avg_kmh(cur.get("moving_km"), cur.get("moving_s"), 2),
        "max_speed_kmh": cur.get("max_speed") or 0, "altitude_m": cur.get("altitude"),
        "heart_rate": hr, "has_heart_rate": bool(cur.get("hr")), "strap": cur.get("strap"),
        "zone": {"min": zmin, "max": zmax}, "zone_status": E.hr_zone_status(hr, zmin, zmax),
        "has_location": cur.get("last_lat") is not None, "route": E.thin(cur.get("route") or [], LIVE_ROUTE_POINTS),
        "last": [cur["last_lat"], cur["last_lng"]] if cur.get("last_lat") is not None else None,
        "save_request": cur.get("save_request"),
        "reconstructed": cur.get("reconstructed") or 0, "events": (cur.get("events") or [])[-5:],
        "bike_id": cur.get("bike_id"), "compare_kind": kind, "auto_paused": R.is_auto_paused(cur),
        "fix_age_s": R.fix_age_s(cur, now_ms), "idle_s": R.idle_s(cur, now_ms), "last_sample_ms": cur.get("last_t"),
        "stale_after_s": R.FIX_STALE_S, "batch_max": R.BATCH_MAX, "still": R.still(cur),
        "lap": R.lap_live(cur, now_ms),
        "ghost": {
            "inside": [{"n": i, **{k: s.get(k) for k in ("id", "name", "distance_m", "pr_time_sec", "entered_ms", "dist_accum")}}
                       for i, s in enumerate(G.order(g.get("inside")), 1)],   # THE order, numbered: 1 is the main one
            "selected": sel, "approach": approach, "nearby": nearby,
            "active": ({k: act.get(k) for k in ("id", "name", "distance_m", "pr_time_sec", "entered_ms", "dist_accum")}
                       if act else None),
            "segment": ({k: segs[sel].get(k) for k in ("id", "name", "distance_m", "pr_time_sec", "start_lat", "start_lng",
                                                       "end_lat", "end_lng")} if sel in segs else None),
            "attempts": (ghost_data or {}).get("attempts") if ghost_data and ghost_data["segment_id"] == sel else [],
            "pr_polyline": (ghost_data or {}).get("pr_polyline") if ghost_data else None,
            "pr_polyline_of": (ghost_data or {}).get("segment_id") if ghost_data else None,
        },
    }


def view_data(q: str = "") -> dict:
    try:
        stamp = store.version(WID)
        db = _load()
        now = time.time() * 1000
        rides = sorted(db.get("sessions") or [], key=lambda s: str(s.get("started_at")), reverse=True)
        out = {
            "status": db.get("status", "idle"),
            "zone": zones(db),
            "rides": [ride_summary(s) for s in rides[:RIDES_IN_VIEW]],
            "rides_total": len(rides),
            "saved_rev": RD.saved_rev(stamp, db),
            "work": db.get("work") or {"act": None, "n": 0},   # the last work act, done even if it changed nothing
            "segments": SP.top(db),                     # the home's few; the list and a page are reads (segment_page.py)
            "segments_total": len(db.get("segments") or []),
            "week": TT.totals(db, "week"),
            "ui": db.get("ui") or {"view": "menu", "n": 0},
            "readiness": db.get("readiness"),
            "paused": False,
            "held": False,
            "ghost_selected": None,                     # the segment the ghost races, while riding inside one
            "ghost_races": "none",                      # its id, always there: the Ghost page ON a segment reads it
            "lap": 0,
            **BK.summary(db),
        }
        cur = db.get("current")
        if db.get("status") == "running" and cur:
            out["current"] = _live(db, cur, now)
            out["paused"], out["held"] = out["current"]["paused"], out["current"]["held"]
            gh = out["current"]["ghost"]           # which one the ghost races, as the bar numbers it (1 is the main one)
            out["ghost_selected"] = next(({"id": s["id"], "n": s["n"], "name": s["name"]} for s in gh["inside"]
                                          if s["id"] == gh["selected"]), None)
            out["ghost_races"] = (out["ghost_selected"] or {}).get("id") or "none"
            out["lap"] = len(cur.get("laps") or [])
        return out
    except Exception as e:  # noqa: BLE001 — a broken store is an empty card that says so, never a dead turn
        return {"status": "idle", "rides": [], "segments": [], "ui": {"view": "menu", "n": 0}, "error": str(e)[:120]}


def ride_detail(db: dict, s: dict) -> dict:
    """Everything the ride's page shows (`ride_page.detail`), with the ride's own row."""
    from . import ride_page
    return {"ride": ride_summary(s), **ride_page.detail(db, s, ride_page.age(db))}


from .told import confirm_values, prompt_digest, read_query, spec_call, would_refuse  # noqa: E402,F401 — the host reads them here
# Every act, read off its handler's own name (`a_<act>`) in the modules that hold them: one name, no second table.
# Imported LAST: the handlers read this module back through an alias.
from . import actions as _AC, ending as _EN, segment_actions as _SA  # noqa: E402
ACTIONS = {n[2:]: getattr(m, n) for m in (_AC, _EN, _SA, BK, RD, SP, ST) for n in vars(m) if n.startswith("a_")}


def apply_action(action: str, payload: dict) -> dict:
    handler = ACTIONS.get(action) if isinstance(action, str) else None
    if handler is None:
        return {"ok": False, "error": "unknown_action", "action": action, "actions": sorted(ACTIONS)}
    try:
        return handler(action, payload if isinstance(payload, dict) else {})
    except NM.Ambiguous as e:              # a name that could be more than one row: the act asks, naming them
        return {"ok": False, "error": "ambiguous", e.what: e.said, "candidates": e.names}
    except Exception as e:  # noqa: BLE001 — an action that breaks says so, it never takes the turn down
        log.warning(f"cycling: {action} failed: {e}")
        return {"ok": False, "error": str(e)[:160]}
