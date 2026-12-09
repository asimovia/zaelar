"""Cycling — the list of rides as ONE internal read, `rides_page` (V2-961 §3.2): a page of 20 by cursor, with the
filters, the search and the sort run HERE, over every ride, never over the rows the card already holds.

`page(db, cursor, q, kind, year, sort)` → the rows, the cursor of the next page (None at the end), how many rides
match, the years he rode in, and each month's totals for the months on the page (`totals(db, "month", now=…)`, the
same function the home's week reads: no second sum).

A row carries a route thumbnail and the moving time, DERIVED from the ride's track and cached beside it
(`rides/<id>.thumb.json`, re-derived when the track changes): never in `state.json`, never a field an importer writes.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import unicodedata
from datetime import datetime, timedelta

from . import bikes as BK
from . import engine as E
from . import totals as TT
from . import tracks as T

_log = logging.getLogger(__name__)

SIZE = 20
_SORT_BY = {"longest": "distance_km", "fastest": "avg_speed_kmh"}   # the field a sort ranks by; anything else is the newest first
KINDS = BK.KINDS                                                    # one declaration of the bike kinds (`bikes.py`)
THUMB_POINTS = 48


def rev(db: dict) -> str:
    """One fact for re-reading: a digest of every SAVED ride, its segment times, the segments, the kinds of the bikes and
    how he compares (the kind in use, the switch). It moves when any of them changes, and never on a batch of the ride
    being recorded (not saved yet). Every list and page of the card reads again on it, nothing by hand."""
    saved = {s.get("id") for s in db.get("sessions") or [] if s.get("status") == "done"}
    facts = [[s for s in db.get("sessions") or [] if s.get("id") in saved],
             [a for a in db.get("attempts") or [] if a.get("session_id") in saved], db.get("bikes") or [],
             [{k: v for k, v in g.items() if k != "polyline"} for g in db.get("segments") or []], {**BK.OPTIONS, **(db.get("bike_pref") or {})}]
    return hashlib.sha1(json.dumps(facts, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()[:16]


_REV = {"of": None, "rev": ""}


def saved_rev(stamp, db: dict) -> str:
    """`rev` once per write of the store (`store.version`, taken before the read): every push and reader between two
    writes gets the digest without hashing the saved rides again."""
    if stamp is None or stamp != _REV["of"]:
        _REV.update(of=stamp, rev=rev(db))
    return _REV["rev"]


def _fold(v) -> str:
    n = unicodedata.normalize("NFKD", str(v or ""))
    return "".join(c for c in n if not unicodedata.combining(c)).lower().strip()


def _key(s: dict, sort: str) -> list:
    """The order of a ride in the list, ascending, ending in its id so two rides never tie (the cursor is this key)."""
    t, i = E.ts_ms(s.get("started_at")) or 0, int(s.get("id") or 0)
    field = _SORT_BY.get(sort)
    return [-(s.get(field) or 0), -t, -i] if field else [-t, -i]


def _month_end(d: datetime) -> datetime:
    first_next = (d.replace(day=1) + timedelta(days=32)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return first_next - timedelta(microseconds=1)


def thumb(s: dict) -> dict:
    """The ride's route as an SVG path in a 100×100 box (its shape kept) and its moving time, from the track, cached
    beside it while the track stays the same file."""
    rid = s.get("id")
    if s.get("status") != "done":
        return {"path": "", "moving_sec": None}         # the ride being recorded has no thumbnail until it is saved
    try:
        st = os.stat(T.path(rid))
        stamp = [st.st_mtime_ns, st.st_size]
    except (OSError, TypeError, ValueError):
        return {"path": "", "moving_sec": None}
    cache = T.thumb_path(rid)
    try:
        with open(cache, encoding="utf-8") as f:
            got = json.load(f)
        if got.get("stamp") == stamp:
            return {"path": got.get("path") or "", "moving_sec": got.get("moving_sec")}
    except (OSError, ValueError) as e:
        _log.debug("cycling.rides: thumbnail of %s derived again: %s", rid, e)   # not derived yet, or a torn file
    tps = E._geo(T.load(rid))
    stats = E.compute_session_stats(tps) or {}
    out = {"path": _svg_path(tps), "moving_sec": stats.get("moving_time_sec")}
    try:
        tmp = cache + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({**out, "stamp": stamp}, f, separators=(",", ":"))
        os.replace(tmp, cache)
    except OSError as e:
        _log.debug("cycling.rides: thumbnail of %s not cached: %s", rid, e)      # derived again next time
    return out


def _svg_path(tps: list) -> str:
    if len(tps) < 2:
        return ""
    import math
    lat0 = sum(p["lat"] for p in tps) / len(tps)
    k = math.cos(math.radians(lat0))
    xy = [(p["lng"] * k, -p["lat"]) for p in E.thin(tps, THUMB_POINTS)]
    x0, x1 = min(x for x, _ in xy), max(x for x, _ in xy)
    y0, y1 = min(y for _, y in xy), max(y for _, y in xy)
    span = max(x1 - x0, y1 - y0) or 1e-9
    ox, oy = (100 - (x1 - x0) / span * 92) / 2, (100 - (y1 - y0) / span * 92) / 2
    pts = [f"{ox + (x - x0) / span * 92:.1f} {oy + (y - y0) / span * 92:.1f}" for x, y in xy]
    return "M" + " L".join(pts)


def _prs(db: dict) -> set:
    return {a.get("session_id") for a in db.get("attempts") or [] if a.get("is_pr")}


def after(cursor):
    """A list's cursor as the sort key it carries; one that is not a sort key is no cursor (the first page)."""
    try:
        got = json.loads(cursor) if cursor else None
    except ValueError as e:
        _log.debug("cycling.rides: a cursor that is no sort key, the first page: %s", e)
        return None
    ok = isinstance(got, list) and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in got)
    return got if ok else None


def page(db: dict, cursor=None, q: str = "", kind=None, year=None, sort: str = "newest", long_enough=False) -> dict:
    sort = sort if sort in _SORT_BY else "newest"
    kind = kind if kind in KINDS else None
    rides = list(db.get("sessions") or [])
    years = sorted({t.year for t in (TT.local(s.get("started_at")) for s in rides) if t}, reverse=True)
    words = _fold(q)
    if words:
        rides = [s for s in rides if words in _fold(s.get("name")) or words in _fold(s.get("locality"))]
    if kind:
        rides = [s for s in rides if BK.kind_of(db, s.get("bike_id")) == kind]
    if long_enough:                                      # what a segment is drawn on: under 1 min or 500 m is a test
        rides = [s for s in rides if s.get("status") == "done" and (s.get("duration_sec") or 0) >= 60
                 and (s.get("distance_km") or 0) >= 0.5]
    if year:
        rides = [s for s in rides if (TT.local(s.get("started_at")) or datetime.min).year == int(year)]
    rides.sort(key=lambda s: _key(s, sort))
    past = after(cursor)
    todo = [s for s in rides if past is None or _key(s, sort) > past]
    rows, prs, months = todo[:SIZE], _prs(db), {}
    out_rows = []
    for s in rows:
        t = TT.local(s.get("started_at"))
        mk = t.strftime("%Y-%m") if t and sort == "newest" else ""      # months group the list only in time order
        if mk and mk not in months:
            m = TT.totals(db, "month", now=_month_end(t))
            months[mk] = {k: m[k] for k in ("km", "time_sec", "climb_m", "rides")}
        th = thumb(s)
        out_rows.append({"id": s.get("id"), "name": s.get("name"), "started_at": s.get("started_at"), "month": mk,
                         "locality": s.get("locality"), "distance_km": s.get("distance_km"), "status": s.get("status"),
                         "duration_sec": s.get("duration_sec"), "moving_sec": th["moving_sec"], "path": th["path"],
                         "kind": BK.kind_of(db, s.get("bike_id")), "bike_id": s.get("bike_id"), "pr": s.get("id") in prs})
    nxt = json.dumps(_key(rows[-1], sort)) if len(todo) > SIZE else None
    return {"rows": out_rows, "next": nxt, "matching": len(rides), "years": years, "months": months}


def a_rides_page(action: str, p: dict) -> dict:
    from . import data as _d
    db = _d._load()
    return {"ok": True, **page(db, p.get("cursor"), p.get("q") or "", p.get("kind"), p.get("year"), p.get("sort") or "newest",
                         bool(p.get("long_enough")))}
