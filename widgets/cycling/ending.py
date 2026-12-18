"""Cycling — how a ride ENDS (V2-961 §12.4): stop holds it and opens one choice, save · discard · continue (continue
is `actions.a_resume`). Save closes it with its figures, runs it against the segments, cuts its still ends and lands on
its page; a ride that holds nothing is not kept, and says so. Discard throws it away.

Every module-level name of `data` is read through the alias (`_d.<name>`), so a patch on `data` governs every call.
"""
from __future__ import annotations

import logging
from nucleo import runtime_ids

from . import segments as SG
from . import recorder as R
from . import ride_edit as RE
from . import tracks as T
from .actions import _derive, _drop_ride, _now, _ui

_log = logging.getLogger(__name__)


def a_stop(action: str, p: dict) -> dict:
    """Stop ENDS NOTHING (§12.4): it holds the clock — the pause, his, so moving never ends it — and opens ONE choice,
    Save · Discard · Continue. A misheard «stop» costs one word, never a saved ride."""
    db = _d._load()
    cur = db.get("current")
    if not cur:
        return {"ok": True, "status": "idle", "note": "no ride was being recorded"}
    already = bool(cur.get("held"))
    _hold(cur)
    _d._save(db)
    return {"ok": True, "held": True, "paused": True, "choice": {"save": "save", "discard": "discard", "continue": "resume"}, "already": already}


def _hold(cur):
    if R.is_paused(cur):
        R.claim_pause(cur)                              # an auto-pause becomes his: moving no longer ends it
    else:
        cur.setdefault("pauses", []).append([_now(), None])
    cur["held"] = True
    cur.pop("save_request", None)


def _request_flush(db, cur):
    """Only the current request can finish the hold, even if the same screen records the next ride."""
    _hold(cur)
    cur["save_request"] = runtime_ids.request_token("cycling.save")   # a control token: one request, never an object
    _ui(db, "recording", ride=cur["id"])
    _d._save(db)
    return {"ok": True, "pending": True, "held": True, "saved": False,
            "note": "Waiting for the recording screen to send the last samples. The ride is not saved yet."}


def _save_caller(cur, owner):
    if not isinstance(owner, dict):
        return str(owner or "")  # legacy screen token or a voice request
    if owner.get("ride") != cur["id"]:
        return None
    token = owner.get("token") or ""
    request = owner.get("request")
    if request is not None and (request != cur.get("save_request") or token != cur.get("owner")):
        return None
    return token


def a_save(action: str, p: dict) -> dict:
    """SAVE the ride, held or not («save the ride» while riding is stop + save in one): close it with its summary, run
    it against every segment, cut its still ends, and land on its page. Save never loses what was recorded: a ride with a
    track is saved, moving or not, with distance or not (a walk, a trainer with the phone on the bars: 0 km,
    `moving_sec` None — he can delete it). Only a ride that holds NOTHING — no distance and no trackpoint on disk (a
    fix or a heart rate is kept as a trackpoint) — is not kept, and its result says `saved: false`, a word of its own."""
    db = _d._load()
    cur = db.get("current")
    if not cur:
        return {"ok": True, "status": "idle", "note": "no ride was being recorded"}
    caller = _save_caller(cur, p.get("owner"))
    if caller is None:
        return {"ok": False, "error": "save request expired"}
    if cur.get("final_batch") and caller != cur.get("owner") and (not caller or R.idle_s(cur, _now()) <= R.UNFINISHED_S):
        return _request_flush(db, cur)
    if not cur.get("distance_km") and not T.load(cur["id"]):   # holds NOTHING: no distance and no trackpoint on disk
        _drop_ride(db, cur["id"])
        db["current"], db["status"] = None, "idle"
        _ui(db, "menu")
        _d._save(db)
        return {"ok": True, "status": "idle", "saved": False, "not_kept": cur["id"],
                "why": "NOT saved: nothing was recorded (no distance, no trackpoint, no heart rate), so there was nothing to keep"}
    now = R.end_ms(cur, _now(), caller)   # a batch can carry later fixes; an unfinished ride ends at its data
    if R.is_paused(cur):
        cur["pauses"][-1][1] = now
    sess = SG.get_session(db, cur["id"])
    sess.update(status="done", start_lat=cur.get("start_lat"), start_lng=cur.get("start_lng"),
                timeline=R.timeline(cur, now))       # written once, at the save: never a per-batch figure
    res = _derive(db, sess)
    db["current"], db["status"] = None, "idle"
    _ui(db, "ride", ride=cur["id"])
    _d._save(db)                                     # the ride is saved FIRST: nothing after this can undo the save
    still, cut = _cut_still(cur["id"])
    res, sess = cut or res, SG.get_session(_d._load(), cur["id"]) or sess
    prs = sum(1 for x in res["passes"] if x.get("isPr"))
    return {"ok": True, "status": "idle", "saved": True, "ride": cur["id"], "summary": _d.ride_summary(sess),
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


# Imported LAST, as `actions.py` does: `data` imports these handlers back for its table.
from . import data as _d  # noqa: E402
