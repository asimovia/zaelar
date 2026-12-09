"""Cycling — what the Stats screen shows (V2-961 §3.5), ONE read behind the internal `stats`, the screen's and the
voice's (`read_query` says the same figures). Every total and the span before it is `totals.totals` (the home's «this
week» and the rides list's months read it too); the rest only splits or orders the same rides: by bike kind
(`bikes.session_kind`), time in each heart-rate zone (`ride_page.zones_of`, the hole rule `E.GAP_THRESHOLD_SEC`), the
records (longest, most climb, fastest average over riding time), the segments whose PR a ride of the period holds
(`segments.ranking`, the one order) and the weeks ridden in a row. Only what the data holds: nothing estimated.

Cost: one pass over the saved rides per period; the zones need each ride's track, read once per ride as it is saved
(`_ZONES`, keyed by the ride's own figures and the age), and the whole answer is kept per `saved_rev`, period, day and
age (`_MEMO`), so a period read again, or a push, adds nothing until a saved ride, segment or bike changes.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from . import bikes as BK
from . import engine as E
from . import segments as SG
from . import totals as TT
from . import tracks as T
from . import ride_page as RPG
from .ride_page import zones_of

_ZONES: dict = {}
_MEMO: dict = {}


def _zones(rides: list, age) -> list:
    acc: dict = {}
    for s in rides:
        key = (s["id"], s.get("duration_sec"), s.get("distance_km"), age)
        if key not in _ZONES:
            _ZONES[key] = zones_of(T.load(s["id"]), age)
        for z in _ZONES[key]:
            acc.setdefault(z["zone"], {**z, "sec": 0})["sec"] += z["sec"]
    return [{**z, "sec": E.jround(z["sec"])} for z in sorted(acc.values(), key=lambda z: z["zone"])]


def _record(rides: list, how) -> dict | None:
    got = max(((how(s), s) for s in rides if how(s)), key=lambda x: x[0], default=None)
    return {"value": E.jround(got[0], 2), "ride": got[1]["id"], "name": got[1].get("name"),
            "started_at": got[1].get("started_at")} if got else None


def _prs(db: dict, ids: set) -> list:
    out = []
    for g in db.get("segments") or []:
        head = (SG.ranking(db, g["id"]) or [None])[0]
        if head and head.get("session_id") in ids:
            out.append({"segment": g["id"], "name": g.get("name"), "time_sec": head["time_sec"], "ride": head["session_id"]})
    return out


def streak(db: dict, now) -> dict:
    """Weeks ridden in a row: the run that ends this week (or last week, while this one has no ride yet), and the best."""
    weeks = sorted({TT.week_start(t) for t in (TT.local(s.get("started_at")) for s in db.get("sessions") or []
                                                if s.get("status") == "done") if t})
    best = run = 0
    for i, w in enumerate(weeks):
        run = run + 1 if i and w - weeks[i - 1] == timedelta(days=7) else 1
        best = max(best, run)
    this = TT.week_start(now)
    last = weeks[-1] if weeks else None
    return {"weeks": run if last in (this, this - timedelta(days=7)) else 0, "best": best}


def stats(db: dict, period: str, rev: str = "", now=None) -> dict:
    age = RPG.age(db)
    period, start, now, cur, _ = TT.window(db, period, now)
    key = (rev, period, now.date(), age)
    if rev and key in _MEMO:
        return _MEMO[key]
    rides = [s for s, _ in cur]
    kinds = {}
    for s in rides:
        kinds.setdefault(BK.session_kind(db, s["id"]) or "none", []).append(s)
    out = {"ok": True, **TT.totals(db, period, now), "streak": streak(db, now),
           "kinds": [{"kind": k, **TT.add_up(v)} for k, v in sorted(kinds.items())],
           "zones": _zones(rides, age),
           "records": {"longest_km": _record(rides, lambda s: s.get("distance_km")),
                       "most_climb_m": _record(rides, lambda s: s.get("elevation_gain_m")),
                       "fastest_avg_kmh": _record(rides, lambda s: (s.get("distance_km") or 0) * 3600 / s["duration_sec"]
                                                  if (s.get("duration_sec") or 0) > 0 else None)},
           "prs": _prs(db, {s["id"] for s in rides})}
    if rev:
        _MEMO.clear() if len(_MEMO) > 32 else None
        _MEMO[key] = out
    return out


def said(db: dict, now=None) -> str:
    """The figures the Stats screen shows, as the voice reads them (`data.read_query`): each period with the one before,
    the year by month and every year (riding time in minutes). Only `totals.totals` and the streak: the zones need every
    track and are worked out when the screen asks, never for a voice read that does not say them."""
    def line(name, t):
        return f"{name}: {t['km']} km, {t['time_sec'] // 60} min riding, {t['climb_m']} m climb, {t['rides']} rides"
    now = (now or datetime.now()).astimezone()
    day = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")[TT.WEEK_STARTS]
    out = [f"Totals (the Stats screen; weeks start on {day}) — every total he asks for is one of these, never a sum of"
           " the rides listed below:"]
    for p in TT.PERIODS:
        st = {**TT.totals(db, p, now), "streak": streak(db, now) if p == "all" else None}
        out.append(line(f"this {p} (from {st['start']})" if p != "all" else f"all time (from {st['start']})", st))
        if st["previous"]:
            out.append(line(f"the {p} before", st["previous"]))
        if p == "year":
            out.append("this year by month (km): " + ", ".join(f"{i + 1}: {k}" for i, k in enumerate(st["bars"])))
        if p == "all":
            y0 = int(st["start"][:4])
            out.append("by year (km): " + ", ".join(f"{y0 + i}: {k}" for i, k in enumerate(st["bars"])))
            out.append(f"weeks ridden in a row: {st['streak']['weeks']} (best {st['streak']['best']})")
    return "\n".join(out)


def a_stats(action: str, p: dict) -> dict:
    """The internal read of the Stats screen: one period (`period`: week, month, year, all)."""
    from . import data as _d
    from . import rides as RD
    stamp = _d.store.version(_d.WID)
    db = _d._load()
    return stats(db, str(p.get("period") or "week"), RD.saved_rev(stamp, db))
