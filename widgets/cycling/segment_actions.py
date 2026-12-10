"""What each cycling action on SEGMENTS and on the open services does, one function per action (V2-901); the rest
are in `actions.py`, and `data.ACTIONS` maps the manifest's names to both.

Every module-level name of `data` is read through the alias (`_d.<name>`), so a patch on `data` governs every call.
"""
from __future__ import annotations

import time

from . import engine as E
from . import ghost as G
from . import names as NM
from . import net
from . import readiness as RD
from . import segments as SG
from . import tracks as T

_DETAIL_BUDGET_S = 6.5        # a network action stops starting calls past this (the widget pool allows 8 s)


# ── Segments ─────────────────────────────────────────────────────────────────────────────────────────────────────

def _geometry(db: dict, p: dict) -> tuple[dict | None, dict]:
    """The stretch between two km of the ride (`segments.cut`): the figure his editor's profile shows, by hand or said."""
    s = _d.resolve_ride(db, p.get("ride"))
    if not s:
        return None, _refused("ride_not_found")
    tps = T.load(s["id"])
    if not tps:
        return None, _refused("no_track", "this ride has no trackpoints")
    try:
        a, b = float(p["from_km"]), float(p["to_km"])
    except (KeyError, TypeError, ValueError):
        return None, _refused("km_needed", "from_km and to_km are the km of the ride where it starts and ends")
    geo = SG.cut(tps, a, b)
    if not geo or (geo["distance_m"] or 0) < 50:
        return None, _refused("too_short", "the start and the end are the same place: mark a longer stretch")
    return {**geo, "ride": s["id"]}, {}


def _refused(err: str, note: str = "") -> dict:
    """A refusal is a WORD the card says in his language; the guidance for the model rides in its own field."""
    return {"ok": False, "error": err, **({"note": note} if note else {})}


def _ranked(db: dict, seg: dict, before) -> dict:
    """Every earlier ride ranked on the segment as it now runs (`backfill_segment_attempts`: the matcher and the
    attempt a saved ride records, the same owner as at the save), said in figures."""
    res = SG.backfill_segment_attempts(db, seg["id"], T.load)
    pr = res["segment"]["pr_time_sec"]
    return {"times_ranked": len(res["ranking"]), "pr_time_sec": pr, "pr_before_sec": before, "pr_changed": pr != before}


def _taken(db: dict, name: str, but=None) -> dict | None:
    """A segment's name names ONE segment (`names.taken`): another one already called so is a refusal by word."""
    hit = NM.taken(db.get("segments") or [], name, but)
    return {"ok": False, "error": "name_taken", "segment": hit["id"], "name": hit.get("name"),
            "note": "redo_segment redraws that segment, rename_segment renames it; or give this one another name"} if hit else None


def a_create_segment(action: str, p: dict) -> dict:
    db = _d._load()
    name = str(p.get("name") or "").strip()[:_NAME_MAX]
    if not name:
        return _refused("name_needed", "a segment needs a name")
    if _taken(db, name):
        return _taken(db, name)
    geo, err = _geometry(db, p)
    if not geo:
        return err
    seg = {"id": SG._next_id(db, "segment"), "name": name, "distance_m": geo["distance_m"],
           "start_lat": geo["start_lat"], "start_lng": geo["start_lng"], "end_lat": geo["end_lat"],
           "end_lng": geo["end_lng"], "polyline": geo["polyline"], "ele_gain_m": geo["ele_gain_m"],
           "pr_time_sec": None, "pr_session_id": None, "pr_at": None, "attempts": 0,
           "source": "manual_post", "created_at": E.now_iso(), "ride": geo["ride"]}
    db.setdefault("segments", []).append(seg)
    got = _ranked(db, seg, None)                                   # every earlier ride, ranked
    _ui(db, "segment", segment=seg["id"], part="ranking")
    _d._save(db)
    return {"ok": True, "segment": seg["id"], "name": name, "distance_m": seg["distance_m"], **got}


@NM.on_row("segment")
def a_redo_segment(db: dict, seg: dict, p: dict) -> dict:
    geo, err = _geometry(db, {**p, "ride": p.get("ride") or SG.drawn_on(db, seg)})
    if not geo:
        return err
    name = str(p.get("name") or "").strip()[:_NAME_MAX]
    if name and _taken(db, name, seg["id"]):
        return _taken(db, name, seg["id"])
    seg["name"] = name or seg.get("name")
    before = seg.get("pr_time_sec")
    seg.update({k: geo[k] for k in ("start_lat", "start_lng", "end_lat", "end_lng", "distance_m", "polyline", "ele_gain_m", "ride")})
    got = _ranked(db, seg, before)                                  # every earlier ride, ranked again on the new path
    _ui(db, "segment", segment=seg["id"], part="ranking")
    _d._save(db)
    on = SG.get_session(db, geo["ride"]) or {}                     # the ride it counted on: he may not know which
    return {"ok": True, "segment": seg["id"], "name": seg.get("name"), "distance_m": seg["distance_m"],
            "ride": {"id": geo["ride"], "name": on.get("name"), "started_at": on.get("started_at")}, **got}


@NM.on_row("segment")
def a_rename_segment(db: dict, seg: dict, p: dict) -> dict:
    name = str(p.get("name") or "").strip()[:_NAME_MAX] or seg.get("name") or "Segment"
    if _taken(db, name, seg["id"]):
        return _taken(db, name, seg["id"])
    seg["name"] = name
    _d._save(db)
    return {"ok": True, "segment": seg["id"], "name": seg["name"]}


@NM.on_row("segment")
def a_delete_segment(db: dict, seg: dict, p: dict) -> dict:
    db["segments"] = [s for s in db.get("segments") or [] if s.get("id") != seg["id"]]
    kept = [a for a in db.get("attempts") or [] if a.get("segment_id") != seg["id"]]
    times = len(db.get("attempts") or []) - len(kept)
    db["attempts"] = kept
    cur = db.get("current")
    if cur:
        g = cur.get("ghost") or {}
        g["inside"] = [s for s in g.get("inside") or [] if s["id"] != seg["id"]]
        if g.get("selected") == seg["id"]:
            g["selected"] = g["inside"][0]["id"] if g["inside"] else None
    if (db.get("ui") or {}).get("segment") == seg["id"]:
        _ui(db, "segments")
    _d._save(db)
    # what it did, in figures and by name (a bare id read as «3 deleted» was said as three segments)
    return {"ok": True, "deleted_segment": seg["id"], "name": seg.get("name") or "", "times_deleted": times}


def _worked(db: dict, act: str) -> None:
    """A work act's own end state (`work` in the view): the last work act that FINISHED, and a count that moves on
    every finished run — so «done» is readable even when the run changed nothing (no new pass, no gap to fill).
    Written only when the work is finished, never because the handler ran. For acts with no target value to read (a
    recount, a rebuild); an act whose end is a value (a name, an option) is read by that value instead. A future work
    act calls this, and nothing else."""
    db["work"] = {"act": act, "n": int((db.get("work") or {}).get("n") or 0) + 1}


@NM.on_row("segment")
def a_recalc_segment(db: dict, seg: dict, p: dict) -> dict:
    res = SG.backfill_segment_attempts(db, seg["id"], T.load)
    _worked(db, "recalc_segment")
    _d._save(db)
    return {"ok": True, "segment": seg["id"], "passes": len(res["ranking"]), "pr_time_sec": res["segment"]["pr_time_sec"]}


def inside_pick(db: dict, n=None, ref=None) -> tuple[dict | None, list]:
    """The segment he is inside that a call names, and the ones he is inside in THE order (`ghost.order`, 1 is the
    main one): by its number (`n`) or by the segment (`ref`: a name, said among the ones he is inside first, or an
    id, as in every act). Both sent: the segment wins — an identity; the number is a position that moves."""
    cur = db.get("current") or {}
    inside = G.order((cur.get("ghost") or {}).get("inside"))
    if ref not in (None, ""):
        seg = (next((s for s in inside if str(s["id"]) == str(ref).strip()), None) if str(ref).strip().isdigit()
               else NM.pick(inside, ref, lambda s: [s.get("name")], "segment")) or _d.resolve_segment(db, ref)
    else:
        k = int(n) if str(n or "").strip().isdigit() else 0
        seg = inside[k - 1] if 0 < k <= len(inside) else None
    return (seg if seg and any(s["id"] == seg["id"] for s in inside) else None), inside


def race(db: dict, n=None, ref=None) -> dict:
    """The ghost races the segment a call names — the one function behind the pill (`ghost_select`) and the Ghost
    page's address (`show` part ghost + segment). Not inside it: refused with the numbered list, never dropped."""
    cur = db.get("current")
    if not cur:
        return {"ok": False, "error": "no ride is being recorded"}
    seg, inside = inside_pick(db, n, ref)
    if not seg or not G.select(cur, seg["id"]):
        return {"ok": False, "error": "not inside that segment now",
                "inside": [f"{i} · {s['name']}" for i, s in enumerate(inside, 1)]}
    return {"ok": True, "selected": seg["id"], "n": next(i for i, s in enumerate(inside, 1) if s["id"] == seg["id"]),
            "name": seg.get("name")}


def racing(db: dict) -> dict | None:
    """The segment the ghost races now, as the bar numbers it: {n, name}, or None outside a segment."""
    cur = db.get("current") or {}
    sel = (cur.get("ghost") or {}).get("selected")
    _, inside = inside_pick(db)
    return next(({"n": i, "name": s.get("name")} for i, s in enumerate(inside, 1) if s["id"] == sel), None)


def a_ghost_select(action: str, p: dict) -> dict:
    """Which of the segments he is inside the ghost races (`race`), with no change of page. One act, the bar's tap
    and the voice."""
    db = _d._load()
    res = race(db, p.get("n"), p.get("segment"))
    if res.get("ok"):
        _d._save(db)
    return res


# ── Readiness, gaps, the ride's town and temperature (the network actions) ───────────────────────────────────────

def a_readiness(action: str, p: dict) -> dict:
    db = _d._load()
    if not p.get("force") and RD.fresh(db.get("readiness")):
        return {"ok": True, "cached": True, **db["readiness"]}
    lat, lng = p.get("lat"), p.get("lng", p.get("lon"))
    r = RD.compute(db, lat, lng)
    db["readiness"] = r
    _d._save(db)
    return {"ok": True, **r}


@NM.on_row("ride")
def a_reconstruct_gaps(db: dict, s: dict, p: dict) -> dict:
    """Rebuild every GPS gap over 30 s of a saved ride along real roads; as many as fit this call, the rest on the
    next one (it says how many are left)."""
    t0 = time.time()
    gaps = E.find_gaps(T.load(s["id"]))
    filled, inserted, added_m, failures, virt_all = 0, 0, 0.0, 0, []
    for g in gaps:
        if time.time() - t0 > _DETAIL_BUDGET_S - net.TIMEOUT_S:
            break
        rt = net.route(g["prev"], g["curr"])
        if not rt or not rt.get("coordinates"):
            failures += 1
            continue
        virt = E.interpolate_trackpoints(g["prev"], g["curr"], rt["coordinates"])
        virt_all += virt
        filled += 1
        inserted += len(virt)
        added_m += rt.get("distance_m") or 0
    T.merge(s["id"], virt_all)
    left = max(0, len(gaps) - filled - failures)
    if not left and not failures:                       # finished (no gap found counts): only then «done»
        _worked(db, "reconstruct_gaps")
    _d._save(db)
    out = {"gaps_found": len(gaps), "gaps_filled": filled, "trackpoints_inserted": inserted,
           "distance_added_m": E.jround(added_m), "failures": failures, "left": left}
    if gaps and failures == len(gaps):
        return {"ok": False, "error": "route_failed", **out,
                "why": f"no gap rebuilt: the road-routing service gave no route for any of the {len(gaps)} gap(s)"}
    return {"ok": True, **out}


def a_enrich(action: str, p: dict) -> dict:
    """The town a ride started in and the temperature it was ridden in (best-effort, one ride per call)."""
    db = _d._load()
    s = _d.resolve_ride(db, p.get("ride"))
    if not s or s.get("start_lat") is None:
        return {"ok": False, "error": "ride_not_found" if not s else "no position"}
    changed = False
    if not s.get("locality"):
        place = net.locality(s["start_lat"], s["start_lng"], str(p.get("lang") or "en")[:5])
        if place:
            s["locality"], changed = place, True
        else:
            s["locality_tried"] = True
    if s.get("weather_temp_c") is None and s.get("status") == "done":
        t = net.temp_at(s["start_lat"], s["start_lng"], s.get("started_at"))
        if t is not None:
            s["weather_temp_c"], changed = t, True
        else:
            s["temp_tried"] = True
    _d._save(db)
    return {"ok": True, "ride": s["id"], "locality": s.get("locality"), "weather_temp_c": s.get("weather_temp_c"),
            "changed": changed}


# Imported LAST, after every handler exists: `data` imports these handlers back for its table, so either module can be
# imported first without meeting the other half-built (a circular import, `test_every_live_module_imports`).
from . import data as _d  # noqa: E402
from .actions import _NAME_MAX, _ui  # noqa: E402
