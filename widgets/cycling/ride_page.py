"""Cycling — what one saved ride's page reads (V2-961 P4): ONE read, `detail`, behind the internal `ride_detail`.

- `series`: the ride as one line of rows, their columns named once in COLS (sent as `cols`: the card resolves its
  indexes from it), thinned to at most SERIES_POINTS (every k-th row, ends kept: a peak between two kept rows is in
  the figures, not on the chart). The charts and the map read the SAME rows, so a scrub at row i is one instant.
- `zones`: the time spent in each heart-rate zone (Z1–Z5 from his age, the zones the card already shows); a stretch
  between two readings longer than a GPS gap (`E.GAP_THRESHOLD_SEC`) counts nothing, nor does a pause (no samples).
- `laps`: the laps the recorder worked out at the save (their first reader); `splits`: every km, as before.
- `attempts`: each segment the ride crossed, with the PR, the delta and his position; with «only the same kind» on,
  among rides of THIS ride's kind (the kinds are never compared), and where on the series it starts and ends.
"""
from __future__ import annotations

from . import bikes as BK, engine as E, recorder as R, segments as SG, tracks as T, trackstats as TS

SERIES_POINTS = 400
COLS = ("km", "lat", "lng", "alt", "speed", "hr", "t")
T_COL = COLS.index("t")


def t0_ms(tps: list):
    """The ride's first located point."""
    first = next((p for p in tps if p.get("lat") is not None and p.get("ts")), None)
    return E.ts_ms(first["ts"]) if first else None


def secs(s: dict, tps: list):
    """The ONE clock of a ride's page, its marks and its cut: RIDING time (`recorder.elapsed_s` over its timeline,
    pauses out), the length every figure of the ride is said in. A ride with no timeline (it cannot be cut) counts
    from its first located point."""
    tl = s.get("timeline")
    if tl:
        return lambda ms: R.elapsed_s(tl, ms)
    t0 = t0_ms(tps) or 0
    return lambda ms: E.jround((ms - t0) / 1000)


def _series(geo: list, at) -> list:
    out = []
    for km, p in SG.along(geo):                     # the ONE km of a ride (the editor and a cut count in it too)
        alt, sp = p.get("altitude_m"), p.get("speed_kmh")
        row = {"km": E.jround(km, 3), "lat": p["lat"], "lng": p["lng"], "alt": None if alt is None else E.jround(alt, 1),
               "speed": None if sp is None else E.jround(sp, 1), "hr": p.get("heart_rate") or None,
               "t": at(E.ts_ms(p["ts"]))}
        out.append([row[c] for c in COLS])
    return out


def age(db: dict):          # his age, its one reader: every zone is his age's
    return (db.get("zone") or {}).get("age")


def zones_of(tps: list, age) -> list:
    """Seconds in each zone: a reading counts until the next one (at most GAP_S)."""
    z = E.default_hr_zones(age)
    keys = ("z1", "z2", "z3", "z4", "z5")
    sec = dict.fromkeys(keys, 0.0)
    hrs = [(E.ts_ms(p["ts"]), p["heart_rate"]) for p in tps if p.get("ts") and p.get("heart_rate")]
    for (t, bpm), (t2, _) in zip(hrs, hrs[1:]):
        dt = (t2 - t) / 1000
        if 0 < dt <= E.GAP_THRESHOLD_SEC:
            k = next((k for k in reversed(keys) if bpm >= z[k]["min"]), "z1")
            sec[k] += dt
    return [{"zone": k, "sec": E.jround(sec[k]), "min": z[k]["min"], "max": z[k]["max"], "name": z[k]["name"]}
            for k in keys] if any(sec.values()) else []


def _attempts(db: dict, s: dict, series: list, at) -> list:
    """The segments crossed, judged among rides of this ride's kind when the kinds are kept apart, and where each sits
    on the series (row indexes)."""
    kind = BK.session_kind(db, s["id"]) if BK.pref(db)["same_kind"] else None
    out = []
    for a in SG.list_session_attempts(db, s["id"]):
        same = [x["time_sec"] for x in db.get("attempts") or [] if x.get("segment_id") == a["segment_id"]
                and (x.get("time_sec") or 0) > 0 and (not kind or BK.session_kind(db, x.get("session_id")) == kind)]
        best = min(same) if kind and same else a.get("pr_time_sec")
        out.append({**a, "pr_time_sec": best, "position": sorted(same).index(a["time_sec"]) + 1 if a["time_sec"] in same else None,
                    "of": len(same), "rows": _rows(series, a, at)})
    return out


def _rows(series: list, a: dict, at) -> list | None:
    if not series or not a.get("started_at") or not a.get("ended_at"):
        return None
    lo, hi = at(E.ts_ms(a["started_at"])), at(E.ts_ms(a["ended_at"]))
    idx = [i for i, r in enumerate(series) if lo <= r[T_COL] <= hi]
    return [idx[0], idx[-1]] if idx else None


def restorable(s: dict) -> bool:
    """A trimmed ride whose original is still there: the way back exists (its timeline AND its kept track)."""
    return bool(s.get("timeline_orig")) and T.has_original(s["id"])


def _stats(s: dict, tps: list) -> dict | None:
    """The track's stats with the ride's OWN moving time (`moving_sec`, the save's): one figure, read, not worked out again."""
    st = TS.compute_session_stats(tps)
    return {**st, "moving_time_sec": s["moving_sec"]} if st and s.get("moving_sec") is not None else st


def detail(db: dict, s: dict, age=None) -> dict:
    """Everything the ride's page shows, in one read."""
    tps = T.load(s["id"])
    geo = SG.located(tps)
    at = secs(s, tps)
    series = E.thin(_series(geo, at), SERIES_POINTS)
    gaps = E.find_gaps(tps)
    return {
        "cols": list(COLS), "series": series,
        "stats": _stats(s, tps), "splits": TS.compute_session_splits(tps, 1),
        "laps": s.get("laps") or [], "zones": zones_of(tps, age), "trimmable": bool(s.get("timeline")),
        "restorable": restorable(s),
        "attempts": _attempts(db, s, series, at),
        "gaps": [{"gap_sec": g["gap_sec"], "idx": g["idx"]} for g in gaps],
        "reconstructed_count": sum(1 for p in tps if p.get("source") == "reconstructed"),
        "trackpoint_count": len(tps),
    }
