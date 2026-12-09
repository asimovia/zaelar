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
from . import tracks as T

WID = "cycling"
DB_VERSION = 2   # 2: bikes (`bikes`, `bike_pref`) and the bike of each ride (`bike_id`)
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


def _migrate(db: dict, _from_v) -> dict:
    """1 → 2: no bikes yet, and every ride he already has is «unassigned» (`bike_id` None) until he says which."""
    base = _default()
    for k, v in base.items():
        db.setdefault(k, v)
    for sess in db.get("sessions") or []:
        sess.setdefault("bike_id", None)
    return db


def _load() -> dict:
    return store.load(WID, _default(), version=DB_VERSION, migrate=_migrate)


def _save(db: dict) -> None:
    store.save(WID, db)




def zones(db: dict) -> dict:
    z = db.get("zone") or {}
    d = E.default_hr_zones(z.get("age"))
    return {"min": z.get("min") or d["z2"]["min"], "max": z.get("max") or d["z2"]["max"], "age": z.get("age"),
            "defaults": d}


# ── Rides, segments: what the lists show and how a spoken reference finds one ────────────────────────────────────

def ride_summary(s: dict) -> dict:
    keys = ("id", "name", "started_at", "ended_at", "status", "duration_sec", "distance_km", "avg_speed_kmh",
            "max_speed_kmh", "avg_hr", "max_hr", "elevation_gain_m", "weather_temp_c", "locality", "start_lat",
            "start_lng", "locality_tried", "temp_tried", "bike_id")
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
    r = str(ref).strip().lower()
    if r.isdigit():
        return SG.get_session(db, int(r))
    if r in ("last", "latest", "última", "ultima", "la última", "la ultima", "the last one", "last ride"):
        done = [s for s in rides if s.get("status") == "done"]
        return done[0] if done else (rides[0] if rides else None)
    return NM.pick(rides, ref, lambda s: [s.get("name"), s.get("locality"), str(s.get("started_at") or "")[:10],
                                          _ride_label(s)], "ride")


def resolve_segment(db: dict, ref) -> dict | None:
    if ref is None or ref == "":
        return None
    if isinstance(ref, (int, float)) and not isinstance(ref, bool):
        return SG.get_segment(db, int(ref))
    r = str(ref).strip().lower()
    if r.isdigit():
        return SG.get_segment(db, int(r))
    return NM.pick(db.get("segments") or [], ref, lambda s: [s.get("name")], "segment")


def ref_index() -> list[dict]:
    """The rides and segments a spoken reference can name («yesterday's ride», «the climb»)."""
    try:
        db = _load()
        out = [{"id": str(s["id"]), "label": _ride_label(s), "field": "ride", "hint": "ride"}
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
        "id": cur["id"], "owner": cur.get("owner"), "started_ms": cur["started_ms"],
        "countdown_until_ms": cur["countdown_until_ms"], "paused": R.is_paused(cur), "elapsed_s": el,
        "distance_km": E.jround(cur["distance_km"], 3), "speed_kmh": cur.get("speed") or 0,
        "avg_speed_kmh": E.jround(cur["distance_km"] / (el / 3600), 2) if el and cur["distance_km"] else None,
        "max_speed_kmh": cur.get("max_speed") or 0, "altitude_m": cur.get("altitude"),
        "heart_rate": hr, "has_heart_rate": bool(cur.get("hr")),
        "zone": {"min": zmin, "max": zmax}, "zone_status": E.hr_zone_status(hr, zmin, zmax),
        "has_location": cur.get("last_lat") is not None, "route": E.thin(cur.get("route") or [], LIVE_ROUTE_POINTS),
        "last": [cur["last_lat"], cur["last_lng"]] if cur.get("last_lat") is not None else None,
        "reconstructed": cur.get("reconstructed") or 0, "events": (cur.get("events") or [])[-5:],
        "bike_id": cur.get("bike_id"), "compare_kind": kind, "auto_paused": R.is_auto_paused(cur),
        "fix_age_s": R.fix_age_s(cur, now_ms), "idle_s": R.idle_s(cur, now_ms), "last_sample_ms": cur.get("last_t"),
        "stale_after_s": R.FIX_STALE_S, "unfinished_after_s": R.UNFINISHED_S,
        "lap": R.lap_live(cur, now_ms),
        "ghost": {
            "inside": [{k: s.get(k) for k in ("id", "name", "distance_m", "pr_time_sec", "entered_ms", "dist_accum")}
                       for s in g.get("inside") or []],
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
            "segments": SP.top(db),                     # the home's few; the list and a page are reads (segment_page.py)
            "segments_total": len(db.get("segments") or []),
            "week": TT.totals(db, "week"),
            "ui": db.get("ui") or {"view": "menu", "n": 0},
            "readiness": db.get("readiness"),
            "paused": False,
            "lap": 0,
            **BK.summary(db),
        }
        cur = db.get("current")
        if db.get("status") == "running" and cur:
            out["current"] = _live(db, cur, now)
            out["paused"] = out["current"]["paused"]
            out["lap"] = len(cur.get("laps") or [])
        return out
    except Exception as e:  # noqa: BLE001 — a broken store is an empty card that says so, never a dead turn
        return {"status": "idle", "rides": [], "segments": [], "ui": {"view": "menu", "n": 0}, "error": str(e)[:120]}


def ride_detail(db: dict, s: dict) -> dict:
    """Everything the ride's page shows (`ride_page.detail`), with the ride's own row."""
    from . import ride_page
    return {"ride": ride_summary(s), **ride_page.detail(db, s, (db.get("zone") or {}).get("age"))}


def _bikes_line(db: dict) -> str:
    b, bikes = BK.in_use(db), db.get("bikes") or []
    if not bikes:
        return "; no bikes yet"
    names = ", ".join(f"{x.get('name')} ({x.get('kind')})" for x in bikes)
    return (f"; bikes: {names}; riding: {b.get('name') if b else 'none chosen'}; compares only with the same kind: "
            f"{'yes' if BK.pref(db)['same_kind'] else 'no'}")


def read_query(question: str) -> str:
    """The Stats screen's totals first, then the saved rides and the segments as records (`widgets/read.py`'s seam): the
    totals answer «how much», the rows only name a thing (`stats.said`), so no total is a sum of rows; a ride's id, its
    riding time (`duration_sec`: what a trim counts on, the length every figure of it is said in) and whether it can be
    cut or put back; a segment's id, name, length, PR and count as he is compared now, in the list's order. The same
    rows whatever is asked: the row is chosen by the model, never by matching words here."""
    try:
        db = _load()
        saved = [s for s in sorted(db.get("sessions") or [], key=lambda s: str(s.get("started_at")), reverse=True)
                 if s.get("status") == "done"]
        every = SP.ordered(db)
        done, segs = saved[:RIDES_IN_VIEW], every[:SEGMENTS_IN_READ]
    except Exception as e:  # noqa: BLE001 — a broken read answers nothing, said
        log.warning(f"cycling: read_query failed: {e}")
        return ""
    from .ride_edit import SAY, hms
    from .ride_page import restorable
    def head(what, shown, total, by):      # a cut list says it is cut, and how the rest is reached
        return f"{what} — {shown} of {total} shown" + (f"; any other is named by its {by}" if shown < total else "")
    return "\n".join([ST.said(db), f"{head('Saved rides, newest first', len(done), len(saved), 'name, town or date')} "
                      f"(to name a ride; totals are above, never the sum of these rows) (trim_ride: {SAY}):"] + [f"ride {s['id']} «{_ride_label(s)}»: duration_sec {s.get('duration_sec')}"
                     + ("" if s.get("timeline") else ", cannot be trimmed (saved before its pauses were kept)")
                     + (", trimmed (restore_ride puts it back)" if restorable(s) else "") for s in done]
                     + [head("Segments, most ridden first", len(segs), len(every), "name") + ":"]
                     + [f"segment {g['id']} «{g.get('name') or ''}»: {(g.get('distance_m') or 0) / 1000:.2f} km, PR "
                        f"{hms(g['pr_time_sec']) if g.get('pr_time_sec') else 'none'}, {g['attempts']} attempts" for g in segs])


def confirm_values(action: str, payload: dict) -> dict:
    """The blanks of this widget's own questions (`confirm_gate.facts`): what a trim keeps and the ride's length."""
    if action != "trim_ride":
        return {}
    from . import ride_edit as RE
    p = payload or {}
    try:
        s = resolve_ride(_load(), p.get("ride"))
        return RE.said(s, *(None if p.get(k) in (None, "") else float(p[k]) for k in ("from_s", "to_s"))) if s else {}
    except (TypeError, ValueError, NM.Ambiguous) as e:   # not seconds, or not one ride: the act refuses it itself
        log.info(f"cycling: confirm_values: {e}")
        return {}


def prompt_digest() -> str:
    """With the card open: the ride in progress (or the last one), so «how fast am I going?» needs no round trip."""
    try:
        db = _load()
        cur = db.get("current")
        if db.get("status") == "running" and cur:
            v = _live(db, cur, time.time() * 1000)
            bits = [f"ride running for {v['elapsed_s'] // 60} min" + (" (auto-paused: standing still)" if v["auto_paused"]
                                                                   else " (paused)" if v["paused"] else "")
                    + (f", lap {v['lap']['n']}" if v["lap"] else ""),
                    f"{v['distance_km']:.2f} km", (f"{v['speed_kmh']} km/h now" if (v["fix_age_s"] or 0) <= R.FIX_STALE_S
                                                   else f"speed not available (no GPS fix for {v['fix_age_s']} s)")]
            if v["avg_speed_kmh"] is not None:
                bits.append(f"avg {v['avg_speed_kmh']} km/h")
            if v["heart_rate"] is not None:
                bits.append(f"heart rate {v['heart_rate']} bpm (zone {v['zone']['min']}-{v['zone']['max']}: "
                            f"{v['zone_status']})")
            elif v["has_heart_rate"]:
                bits.append("heart rate: strap not sending right now")
            else:
                bits.append("no heart-rate strap")
            a = v["ghost"]["active"]
            if a:
                el = (time.time() * 1000 - a["entered_ms"]) / 1000
                pr = f", PR {a['pr_time_sec']} s" if a.get("pr_time_sec") else ""
                bits.append(f"inside segment «{a['name']}» for {int(el)} s{pr}")
            elif v["ghost"]["approach"]:
                bits.append(f"approaching segment «{v['ghost']['approach']['name']}»")
            return "Cycling on screen: " + ", ".join(bits) + _bikes_line(db) + "."
        done = [s for s in sorted(db.get("sessions") or [], key=lambda s: str(s.get("started_at")), reverse=True)
                if s.get("status") == "done"]
        line = f"Cycling on screen: {len(done)} rides, {len(db.get('segments') or [])} segments"
        if done:
            s = done[0]
            from .ride_edit import hms         # its riding time to the second, as the page and a trim count it
            line += (f"; last ride {str(s.get('started_at'))[:10]} {(s.get('distance_km') or 0):.1f} km in "
                     f"{hms(s.get('duration_sec'))} of riding" + (f" from {s['locality']}" if s.get("locality") else ""))
        return line + _bikes_line(db) + "."
    except Exception as e:  # noqa: BLE001 — a broken digest leaves the turn without the figures, never broken
        log.warning(f"cycling: prompt_digest failed: {e}")
        return ""


from .actions import (  # noqa: E402 — the handlers read this module through an alias
    a_start as _a_start, a_lap as _a_lap, a_pause as _a_pause, a_resume as _a_resume, a_stop as _a_stop, a_discard as _a_discard,
    a_claim as _a_claim, a_samples as _a_samples, a_set_zone as _a_set_zone, a_show as _a_show,
    a_ride_detail as _a_ride_detail, a_segment_detail as _a_segment_detail, a_rename_ride as _a_rename_ride,
    a_delete_ride as _a_delete_ride, a_trim_ride as _a_trim_ride, a_restore_ride as _a_restore_ride, a_ride_gpx as _a_ride_gpx,
)
from .segment_actions import (  # noqa: E402
    a_create_segment as _a_create_segment, a_redo_segment as _a_redo_segment, a_rename_segment as _a_rename_segment,
    a_delete_segment as _a_delete_segment, a_recalc_segment as _a_recalc_segment, a_ghost_select as _a_ghost_select,
    a_readiness as _a_readiness, a_reconstruct_gaps as _a_reconstruct_gaps, a_enrich as _a_enrich,
)
from .bikes import (  # noqa: E402
    a_add_bike as _a_add_bike, a_edit_bike as _a_edit_bike, a_delete_bike as _a_delete_bike,
    a_set_bike as _a_set_bike, a_set_compare as _a_set_compare,
)

ACTIONS = {
    "start": _a_start,
    "pause": _a_pause,
    "resume": _a_resume,
    "lap": _a_lap,
    "stop": _a_stop,
    "discard": _a_discard,
    "claim": _a_claim,
    "samples": _a_samples,
    "set_zone": _a_set_zone,
    "show": _a_show,
    "ride_detail": _a_ride_detail,
    "rides_page": RD.a_rides_page,
    "segments_page": SP.a_segments_page,
    "segment_track": SP.a_segment_track,
    "stats": ST.a_stats,
    "segment_detail": _a_segment_detail,
    "rename_ride": _a_rename_ride,
    "delete_ride": _a_delete_ride,
    "trim_ride": _a_trim_ride,
    "restore_ride": _a_restore_ride,
    "ride_gpx": _a_ride_gpx,
    "create_segment": _a_create_segment,
    "redo_segment": _a_redo_segment,
    "rename_segment": _a_rename_segment,
    "delete_segment": _a_delete_segment,
    "recalc_segment": _a_recalc_segment,
    "ghost_select": _a_ghost_select,
    "readiness": _a_readiness,
    "reconstruct_gaps": _a_reconstruct_gaps,
    "enrich": _a_enrich,
    "add_bike": _a_add_bike,
    "edit_bike": _a_edit_bike,
    "delete_bike": _a_delete_bike,
    "set_bike": _a_set_bike,
    "set_compare": _a_set_compare,
}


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
