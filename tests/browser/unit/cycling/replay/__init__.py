"""The cycling replay — a TEST INSTRUMENT (V2-961 §7.3), never shipped in `widgets/`.

A made-up ride, fixed in `ride.json` (never a person's track): a prior ride that makes one segment, then a ride of
~15 min with a 5-s countdown, heart rate, a one-minute pause, a 45-s GPS loss and that segment crossed. It is played
through the SAME doors the phone uses: `start` → `claim` → a `samples` batch every 5 s (what `ride.js` flushes) →
`pause` / `resume` → `stop`. Python drives the actions directly (`play`); the browser drives the card through a fake
`ctx.device().activity()` that hands the same samples to `ride.js`, whose queue sends them through `samples`.

`golden.json` is what today's recorder saves from this input. It was written ONCE, on main, before the live pages
moved to the kit (`python -m tests.browser.unit.cycling.replay golden`), and is never rewritten by a screen change:
a recorder change that moves it says so in its own PR.
"""
from __future__ import annotations

import hashlib
import json
import os

HERE = os.path.dirname(__file__)
RIDE = os.path.join(HERE, "ride.json")
GOLDEN = os.path.join(HERE, "golden.json")
T0 = 1_800_000_000_000          # the instant the replay starts at (ms); the file's times are offsets from it


def load() -> dict:
    with open(RIDE, encoding="utf-8") as f:
        return json.load(f)


def samples_at(batch: list, t0: int = T0) -> list:
    """A batch of the file as the device hands it: its offsets become instants."""
    return [{**s, "t": t0 + s["t"]} for s in batch]


def seed(cyc, ride: dict, auto_pause: bool = False) -> None:
    """The prior ride (saved, with its track), the segment made from it through today's `create_segment`, and the
    ride's options (auto-pause off: the figures main's recorder gave)."""
    from widgets.cycling import tracks
    from widgets.cycling.engine import iso
    p = ride["prior"]
    db = cyc._load()
    db["sessions"] = [{"id": 1, "status": "done", "name": "Prior loop", "started_at": iso(p["t0"]),
                       "ended_at": iso(p["t0"] + p["points"][-1][0]), "duration_sec": p["points"][-1][0] // 1000,
                       "distance_km": p["distance_km"], "avg_speed_kmh": p["avg_speed_kmh"], "bike_id": None}]
    db["next_id"].update(session=2)
    db.setdefault("bike_pref", {"current": None, "same_kind": True})["auto_pause"] = auto_pause
    cyc._save(db)
    tracks.append(1, [{"ts": iso(p["t0"] + t), "lat": la, "lng": lo, "altitude_m": al, "heart_rate": hr,
                       "speed_kmh": p["avg_speed_kmh"], "source": "gps"} for t, la, lo, al, hr in p["points"]])
    r = cyc.apply_action("create_segment", {"ride": "1", "name": ride["segment"]["name"],
                                            "from_km": ride["segment"]["from_km"], "to_km": ride["segment"]["to_km"]})
    assert r.get("ok"), r


OPTIONS = {"off": False, "on": True}     # off: no auto-pause and no lap pressed (main's recorder); on: both


def observe(cyc, seen: set) -> list:
    """What the row shows after a batch: the cases reached by name (its event kinds, a fix older than 15 s)."""
    cur = cyc.view_data().get("current") or {}
    seen.update(e.get("kind") for e in cur.get("events") or [])
    if (cur.get("fix_age_s") or 0) > cur.get("stale_after_s", float("inf")):
        seen.add("stale")
    return cur.get("events") or []


def play(cyc, clock: list, ride: dict | None = None, options: str = "off") -> dict:
    """Every step of the file through the actions, the clock at each step's instant; the figures the save left."""
    ride, on = ride or load(), OPTIONS[options]
    seed(cyc, ride, on)
    owner, events, seen = "replay-phone", [], set()
    for st in ride["steps"]:
        clock[0] = T0 + st["at"]
        a = st["action"]
        if a == "lap" and not on:
            continue
        if a == "samples":
            r = cyc.apply_action("samples", {"owner": owner, "samples": samples_at(st["samples"])})
        else:
            r = cyc.apply_action(a, {"owner": owner} if a == "claim" else {})
            if a == "stop":                              # stop holds the ride; its Save saves it (§12.4)
                assert r.get("held"), r
                r = cyc.apply_action("save", {})
        assert r.get("ok"), (st["at"], a, r)
        if a == "samples":
            events = observe(cyc, seen) or events
        if a == "stop":
            return figures(cyc, r, events, seen)
    raise AssertionError("the file never saves the ride")


def figures(cyc, stop: dict, events: list, seen: set) -> dict:
    """What the save left, the part of it a screen change must not move."""
    from widgets.cycling import tracks
    db = cyc._load()
    s = next(x for x in db["sessions"] if x["id"] == stop["ride"])
    names = {g["id"]: g.get("name") for g in db.get("segments") or []}
    pts = tracks.load(stop["ride"])                     # a point moved without moving a total is seen by its digest
    keep = ("started_at", "ended_at", "status", "duration_sec", "distance_km", "avg_speed_kmh", "max_speed_kmh",
            "avg_hr", "max_hr", "elevation_gain_m", "start_lat", "start_lng")
    return {"ride": {k: s.get(k) for k in keep},
            "trackpoints": len(pts),
            "track_sha1": hashlib.sha1(json.dumps(pts, sort_keys=True).encode()).hexdigest(),
            "passes": stop["passes"], "prs": stop["prs"],
            "attempts": sorted([[names.get(a["segment_id"]), a["session_id"], a["time_sec"], bool(a.get("is_pr"))]
                                for a in db.get("attempts") or []]),          # a segment by its name: its id is minted
            "events": [e.get("kind") for e in events], "laps": s.get("laps"), "timeline": s.get("timeline"), "seen": sorted(k for k in seen if k)}
