"""His bikes (V2-901): a name and a kind — `pedal` or `electric` — and the bike each ride was ridden on.

Comparing a ride on pedals against one on an electric bike is not fair, so every attempt on a segment carries the
kind of its ride's bike, and «compare me only with the same kind» (on by default, remembered) narrows the ghost's
rivals, the ranking and the PR to the kind of the bike in use. A ride with no bike is «unassigned»: it has no kind,
so with the switch on it is nobody's rival.

The bike in use is the one he chose last (`bike_pref.current`): a ride starts on it, «today I'm on the electric» sets
it (and the running ride's, if one runs). Handlers read `data` at call time (`_data()`): `data` and `ghost` import this module.
"""
from __future__ import annotations

from . import engine as E
from . import names as NM
from . import segments as SG

KINDS = ("pedal", "electric")
NAME_MAX = 40
#: His ride options: each a key of `set_option` with its default, kept in the one prefs block (`bike_pref`).
OPTIONS = {"same_kind": True, "auto_pause": False, "ghost_auto": False}


def pref(db: dict) -> dict:
    p = db.setdefault("bike_pref", {})
    for k, v in {"current": None, **OPTIONS}.items():
        p.setdefault(k, v)
    return p


def get(db: dict, bike_id) -> dict | None:
    return next((b for b in db.get("bikes") or [] if b.get("id") == bike_id), None)


def kind_of(db: dict, bike_id) -> str | None:
    b = get(db, bike_id)
    return b.get("kind") if b else None


def resolve(db: dict, ref=None, kind=None) -> dict | None:
    """A bike from its id, its name (the widget's one naming rule, `names.pick`), or — said as «the electric one» —
    its kind when one bike has it. The kind is the model's reading of his words into a declared value, never a word
    list here."""
    bikes = db.get("bikes") or []
    r = str(ref if ref is not None else "").strip()
    if r:                                   # a name was given: it is that bike or none, never one of a kind he did not name
        return next((b for b in bikes if str(b.get("id")) == r), None) or NM.pick(bikes, ref, lambda b: [b.get("name")], "bike")
    k = str(kind or "").strip().lower()
    of_kind = [b for b in bikes if b.get("kind") == k]
    if len(of_kind) > 1:
        raise NM.Ambiguous("bike", k, [b["name"] for b in of_kind])
    return of_kind[0] if of_kind else None


def in_use(db: dict) -> dict | None:
    """The bike of the running ride, else the one he chose last."""
    cur = db.get("current")
    if db.get("status") == "running" and cur:
        return get(db, cur.get("bike_id"))
    return get(db, pref(db)["current"])


def compare_kind(db: dict) -> str | None:
    """The kind every comparison is narrowed to, or None (switch off, or no bike in use)."""
    b = in_use(db)
    return b.get("kind") if b and pref(db)["same_kind"] else None


def session_kind(db: dict, session_id) -> str | None:
    s = next((x for x in db.get("sessions") or [] if x.get("id") == session_id), None)
    return kind_of(db, s.get("bike_id")) if s else None


def same_class(db: dict, session_id, kind: str | None) -> bool:
    """With «only the same kind» on: a ride of that kind, or on no bike (unknown class, it enters; no bike is deduced
    for its day). The ONE filter of the ranking, the PR, the passes, the ghost and a ride's page."""
    return not kind or session_kind(db, session_id) in (None, kind)


def ranking(db: dict, segment_id, kind: str | None) -> list:
    """A segment's timed attempts ridden on a bike of `kind` (every one with None), fastest first, the earlier first on a
    tie: the ONE order of a ranking — the PR is its first row, the segment's page lists it."""
    return SG.ranking(db, segment_id, (lambda a: same_class(db, a.get("session_id"), kind)) if kind else None)


def best_of_kind(db: dict, segment_id, kind: str) -> dict | None:
    """The fastest attempt on a segment ridden on a bike of that kind: the PR the comparison is against."""
    r = ranking(db, segment_id, kind)
    return r[0] if r else None


def segments_for(db: dict, kind: str | None) -> list:
    """The segments as the live ghost should judge them: with the switch on, each one's PR is its same-kind PR."""
    segs = db.get("segments") or []
    if not kind:
        return segs
    out = []
    for s in segs:
        best = best_of_kind(db, s.get("id"), kind)
        out.append({**s, "pr_time_sec": best["time_sec"] if best else None,
                    "pr_session_id": best["session_id"] if best else None})
    return out


def compared(db: dict) -> dict:
    """Segment id → its PR (time, ride, day), its latest time and how many times he rode it AS HE IS COMPARED NOW: with
    «only the same kind» on, all of the kind in use (`kind`; the segment's page and the ghost judge the same way); off,
    every attempt counts."""
    kind = compare_kind(db)
    out = {s.get("id"): {"pr_time_sec": s.get("pr_time_sec"), "pr_session_id": s.get("pr_session_id"), "pr_at": None,
                         "last_time_sec": None, "attempts": 0, "kind": kind} for s in segments_for(db, kind)}
    for a in sorted(db.get("attempts") or [], key=lambda a: str(a.get("started_at") or "")):
        row = out.get(a.get("segment_id"))
        if row is not None and (a.get("time_sec") or 0) > 0 and same_class(db, a.get("session_id"), kind):
            row["last_time_sec"] = a["time_sec"]
            row["attempts"] += 1
            if a.get("session_id") == row["pr_session_id"] and a["time_sec"] == row["pr_time_sec"]:
                row["pr_at"] = a.get("started_at")          # the PR's day: the page names its reference
    return out


def summary(db: dict) -> dict:
    """What the card shows of the bikes: the list with how many rides each has, the one in use, the switch."""
    count: dict = {}
    for s in db.get("sessions") or []:
        count[s.get("bike_id")] = count.get(s.get("bike_id"), 0) + 1
    b = in_use(db)
    return {"bikes": [{**x, "rides": count.get(x.get("id"), 0)} for x in db.get("bikes") or []],
            "bike": dict(b) if b else None, "same_kind": bool(pref(db)["same_kind"]),
            "options": {k: bool(pref(db)[k]) for k in OPTIONS},
            "unassigned_rides": count.get(None, 0)}


def _data():
    """`data`, read at call time: it imports this module (the bikes are part of every view), so not at the top."""
    from . import data
    return data


def _kind(p: dict) -> str | None:
    k = str(p.get("kind") or "").strip().lower()
    return k if k in KINDS else None


# ── Actions ─────────────────────────────────────────────────────────────────────────────────────────────────────

def a_add_bike(action: str, p: dict) -> dict:
    _d = _data()
    db = _d._load()
    name, kind = str(p.get("name") or "").strip()[:NAME_MAX], _kind(p)
    if not name or not kind:
        return {"ok": False, "error": "a bike needs a name and a kind (pedal or electric)"}
    if NM.taken(db.get("bikes") or [], name):
        return _name_taken(db, name)
    b = {"id": SG._next_id(db, "bike"), "name": name, "kind": kind, "created_at": E.now_iso()}
    db.setdefault("bikes", []).append(b)
    if pref(db)["current"] is None:
        pref(db)["current"] = b["id"]
    _d._save(db)
    return {"ok": True, "bike": b}


def _name_taken(db: dict, name: str, but=None) -> dict:
    hit = NM.taken(db.get("bikes") or [], name, but)
    return {"ok": False, "error": "name_taken", "bike": hit["id"], "name": hit.get("name"),
            "note": "a bike's name names one bike: edit_bike changes that one, or give this one another name"}


def a_edit_bike(action: str, p: dict) -> dict:
    _d = _data()
    db = _d._load()
    b = resolve(db, p.get("bike"))
    if not b:
        return {"ok": False, "error": "bike_not_found", "bikes": [x.get("name") for x in db.get("bikes") or []]}
    name = str(p.get("name") or "").strip()[:NAME_MAX]
    if name and NM.taken(db.get("bikes") or [], name, b["id"]):
        return _name_taken(db, name, b["id"])
    if name:
        b["name"] = name
    if _kind(p):
        b["kind"] = _kind(p)
    _d._save(db)
    return {"ok": True, "bike": b}


def a_delete_bike(action: str, p: dict) -> dict:
    """Delete a bike. Its rides are kept: `rides` says whether they become «unassigned» or move to bike `to`; with
    rides and no answer, nothing is deleted and the count comes back so he can be asked."""
    _d = _data()
    db = _d._load()
    b = resolve(db, p.get("bike"))
    if not b:
        return {"ok": False, "error": "bike_not_found"}
    mine = [s for s in db.get("sessions") or [] if s.get("bike_id") == b["id"]]
    what = str(p.get("rides") or "").strip().lower()
    to = resolve(db, p.get("to")) if what == "move" else None
    if mine and what not in ("unassign", "move"):
        return {"ok": False, "error": "has_rides", "rides": len(mine), "choices": ["unassign", "move"]}
    if what == "move" and (not to or to["id"] == b["id"]):
        return {"ok": False, "error": "move needs another bike in `to`"}
    for s in mine:
        s["bike_id"] = to["id"] if to else None
    cur = db.get("current")
    if cur and cur.get("bike_id") == b["id"]:
        cur["bike_id"] = to["id"] if to else None
    db["bikes"] = [x for x in db.get("bikes") or [] if x.get("id") != b["id"]]
    if pref(db)["current"] == b["id"]:
        pref(db)["current"] = to["id"] if to else None
    _d._save(db)
    return {"ok": True, "deleted": b["name"], "rides": len(mine), "moved_to": to["name"] if to else None}


def bike_not_found(db: dict) -> dict:
    return {"ok": False, "error": "bike_not_found",
            "bikes": [{"name": b.get("name"), "kind": b.get("kind")} for b in db.get("bikes") or []]}


def a_set_bike(action: str, p: dict) -> dict:
    """The bike he rides: of a saved ride (`ride`), else the running one and the next ones. `bike` empty with
    `unassigned` true leaves the ride without one."""
    _d = _data()
    db = _d._load()
    clear = p.get("unassigned") in (True, "true", 1)
    b = None if clear else resolve(db, p.get("bike"), p.get("kind"))
    if not b and not clear:
        return bike_not_found(db)
    bid = b["id"] if b else None
    if p.get("ride"):
        s = _d.resolve_ride(db, p.get("ride"))
        if not s:
            return {"ok": False, "error": "ride_not_found"}
        s["bike_id"] = bid
        if (db.get("current") or {}).get("id") == s["id"]:
            db["current"]["bike_id"] = bid
    else:
        pref(db)["current"] = bid
        cur = db.get("current")
        if db.get("status") == "running" and cur:
            cur["bike_id"] = bid
            s = next((x for x in db.get("sessions") or [] if x.get("id") == cur["id"]), None)
            if s:
                s["bike_id"] = bid
    _d._save(db)
    return {"ok": True, "bike": b, "ride": p.get("ride") or None}


def a_set_option(action: str, p: dict) -> dict:
    """ONE act for every ride option (`OPTIONS`): his hand and his voice send the same `{key, value}`."""
    key, v = str(p.get("key") or ""), p.get("value")
    if key not in OPTIONS:
        return {"ok": False, "error": "unknown_option", "options": list(OPTIONS)}
    on = v if isinstance(v, bool) else {"true": True, "false": False}.get(str(v).strip().lower())
    if on is None:                                   # a half-filled call switches nothing on
        return {"ok": False, "error": "value_missing", "key": key, "value": "true (on) or false (off)"}
    _d = _data()
    db = _d._load()
    pref(db)[key] = on
    _d._save(db)
    return {"ok": True, "key": key, "value": pref(db)[key]}
