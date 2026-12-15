"""Cycling — the segments as internal reads (V2-961 §3.4): `segments_page`, the list (a page of 20 by cursor, sorted
HERE over every segment), and `segment_detail`, one segment's page (its PR naming its reference, the ranking, the trend
of his times). Every PR, latest time and count is as he is compared now (`bikes.compared`) and the ranking is
`bikes.ranking` of the kind he compares with: no second copy of either. The pushed state carries only the home's three
most-ridden (`top`), never a row per segment. `segment_track` is the editor's read: the ride's line in its ONE km
(`segments.along`), bounded, so a mark by hand and a stretch said by voice are the same figure.
"""
from __future__ import annotations

import json

from . import bikes as BK
from . import engine as E
from . import ghost as G
from . import rides as RD
from . import segments as SG
from . import tracks as T

SIZE = 20
TOP = 3
RANK_ROWS = 50                 # the ranking's rows on the page (how many there are is said beside it)
TREND_ROWS = 200               # his latest times drawn in the trend
SORTS = ("ridden", "newest", "longest")
EDIT_POINTS = 1000             # the editor's profile and line: at most this many points, the marks are km, never rows


def _key(r: dict, sort: str) -> list:
    """The order of a segment in the list, ascending, ending in its id so two never tie (the cursor is this key)."""
    age = E.newest_first(r)
    return ([-r["attempts"], *age] if sort == "ridden" else [-(r.get("distance_m") or 0), *age] if sort == "longest" else age)


def _grade(s: dict):
    """Its climb over its length, in % (a segment drawn before its climb was kept has none)."""
    d, g = s.get("distance_m") or 0, s.get("ele_gain_m")
    return E.jround(100 * g / d, 1) if g is not None and d else None


def _row(s: dict, c: dict) -> dict:
    pr, last = c.get("pr_time_sec"), c.get("last_time_sec")
    return {"id": s.get("id"), "created_at": s.get("created_at"), "name": s.get("name"), "distance_m": s.get("distance_m"), "grade_pct": _grade(s),
            "pr_time_sec": pr, "last_time_sec": last, "attempts": c.get("attempts") or 0,
            "last_delta_sec": last - pr if last is not None and pr else None}


def rows(db: dict) -> list:
    cmp = BK.compared(db)
    return [_row(s, cmp.get(s.get("id")) or {}) for s in db.get("segments") or []]


def ordered(db: dict, sort: str = "ridden") -> list:
    """Every segment's row in the list's order (the most ridden first unless asked): the home's few, the pages and the
    order a spoken «the second one» counts in are this one order."""
    return sorted(rows(db), key=lambda r: _key(r, sort if sort in SORTS else "ridden"))


def top(db: dict, n: int = TOP) -> list:
    """The home's few: the segments he rides most, as he is compared now."""
    return ordered(db)[:n]


def page(db: dict, cursor=None, sort: str = "ridden") -> dict:
    sort = sort if sort in SORTS else "ridden"
    every = ordered(db, sort)
    after = RD.after(cursor, len(_key({"attempts": 0}, sort)))
    todo = [r for r in every if after is None or _key(r, sort) > after]
    out = todo[:SIZE]
    return {"rows": out, "next": json.dumps(_key(out[-1], sort)) if len(todo) > SIZE else None, "total": len(every),
            "sort": sort}


def detail(db: dict, seg: dict) -> dict:
    """One segment's page: its figures, its path, its PR with the reference it is judged by (the kind, or every bike,
    and the day), the ranking of that kind and his times in the order he rode them."""
    c = BK.compared(db).get(seg["id"]) or {}
    ranked = BK.ranking(db, seg["id"], c.get("kind"))
    rides = {s.get("id"): s for s in db.get("sessions") or []}

    def att(a: dict, place: int) -> dict:
        s = rides.get(a.get("session_id")) or {}
        return {**{k: a.get(k) for k in ("id", "session_id", "started_at", "time_sec", "avg_speed_kmh", "max_speed_kmh",
                                          "avg_hr", "max_hr")},
                "place": place, "temp_c": s.get("weather_temp_c"), "ride_name": s.get("name"),
                "kind": BK.kind_of(db, s.get("bike_id"))}
    g = G.aside("segment page", lambda: G.segment_ghost(db, seg["id"])) or {}
    places = {a.get("id"): i + 1 for i, a in enumerate(ranked)}
    by_day = sorted(ranked, key=lambda a: str(a.get("started_at") or ""))[-TREND_ROWS:]
    return {"segment": {**{k: seg.get(k) for k in ("id", "name", "distance_m", "ele_gain_m", "start_lat", "start_lng",
                                                   "end_lat", "end_lng", "created_at")}, "grade_pct": _grade(seg),
                        "drawn_on": SG.drawn_on(db, seg)},
            "polyline": E.thin(G.polyline_for(seg, g.get("pr_polyline")) or [], 300),
            "pr": {"time_sec": c.get("pr_time_sec"), "at": c.get("pr_at"), "ride": c.get("pr_session_id"),
                   "kind": c.get("kind")},
            "ranking": [att(a, i + 1) for i, a in enumerate(ranked[:RANK_ROWS])], "ranked": len(ranked),
            "trend": [{"n": i, "time_sec": a["time_sec"], "started_at": a.get("started_at"), "place": places[a.get("id")]}
                      for i, a in enumerate(by_day)]}


def a_segments_page(action: str, p: dict) -> dict:
    from . import data as _d
    return {"ok": True, **page(_d._load(), p.get("cursor"), p.get("sort") or "ridden")}


def track(s: dict) -> dict:
    """The editor's read: the ride as [km, lat, lng, alt] rows in its one km, thinned to EDIT_POINTS (ends kept)."""
    rows = [[E.jround(km, 3), p["lat"], p["lng"], None if p.get("altitude_m") is None else E.jround(p["altitude_m"], 1)]
            for km, p in SG.along(SG.located(T.load(s["id"])))]
    return {"ride": {"id": s["id"], "name": s.get("name"), "started_at": s.get("started_at")},
            "cols": ["km", "lat", "lng", "alt"], "rows": E.thin(rows, EDIT_POINTS), "km": rows[-1][0] if rows else 0}


def a_segment_track(action: str, p: dict) -> dict:
    from . import data as _d
    s = _d.resolve_ride(_d._load(), p.get("ride"))
    return {"ok": True, **track(s)} if s else {"ok": False, "error": "ride_not_found"}
