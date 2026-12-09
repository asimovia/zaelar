"""Cycling — what one saved ride's page reads (V2-961 P4): ONE read, `detail`, behind the internal `ride_detail`.

- `series`: the ride as one line of rows `[km, lat, lng, altitude_m, speed_kmh, heart_rate, t_s]`, thinned to at most
  SERIES_POINTS. The charts and the map read the SAME rows, so a scrub at row i is the same instant on both.
- `zones`: the time spent in each heart-rate zone (Z1–Z5 from his age, the zones the card already shows); a stretch
  between two readings longer than a GPS gap counts nothing.
- `laps`: the laps the recorder worked out at the save (their first reader); `splits`: every km, as before.
- `attempts`: each segment the ride crossed, with the PR and his position AS HE IS COMPARED NOW (`bikes.compared`:
  with «only the same kind» on, both among rides of the kind in use), and where on the series it starts and ends.
- `route`: the plain line, for the segment editor.
"""
from __future__ import annotations

from . import bikes as BK, engine as E, segments as SG, tracks as T

SERIES_POINTS = 400
ROUTE_POINTS = 800
GAP_S = 30                       # a stretch between readings longer than this is a hole, not time in a zone


def _series(geo: list) -> list:
    out, km, t0 = [], 0.0, E.ts_ms(geo[0]["ts"]) if geo else 0
    for i, p in enumerate(geo):
        if i:
            km += E.haversine_km(geo[i - 1]["lat"], geo[i - 1]["lng"], p["lat"], p["lng"])
        alt, sp, hr = p.get("altitude_m"), p.get("speed_kmh"), p.get("heart_rate")
        out.append([E.jround(km, 3), p["lat"], p["lng"], None if alt is None else E.jround(alt, 1),
                    None if sp is None else E.jround(sp, 1), hr or None, E.jround((E.ts_ms(p["ts"]) - t0) / 1000)])
    return out


def zones_of(tps: list, age) -> list:
    """Seconds in each zone: a reading counts until the next one (at most GAP_S)."""
    z = E.default_hr_zones(age)
    keys = ("z1", "z2", "z3", "z4", "z5")
    sec = dict.fromkeys(keys, 0.0)
    hrs = [(E.ts_ms(p["ts"]), p["heart_rate"]) for p in tps if p.get("ts") and p.get("heart_rate")]
    for (t, bpm), (t2, _) in zip(hrs, hrs[1:]):
        dt = (t2 - t) / 1000
        if 0 < dt <= GAP_S:
            k = next((k for k in reversed(keys) if bpm >= z[k]["min"]), "z1")
            sec[k] += dt
    return [{"zone": k, "sec": E.jround(sec[k]), "min": z[k]["min"], "max": z[k]["max"], "name": z[k]["name"]}
            for k in keys] if any(sec.values()) else []


def _attempts(db: dict, s: dict, series: list) -> list:
    """The segments crossed, judged as he is compared now, and where each sits on the series (row indexes)."""
    pr = BK.compared(db)
    kind = BK.compare_kind(db)
    t0 = E.ts_ms(s.get("started_at")) if s.get("started_at") else None
    out = []
    for a in SG.list_session_attempts(db, s["id"]):
        same = [x["time_sec"] for x in db.get("attempts") or [] if x.get("segment_id") == a["segment_id"]
                and (x.get("time_sec") or 0) > 0 and (not kind or BK.session_kind(db, x.get("session_id")) == kind)]
        best = (pr.get(a["segment_id"]) or {}).get("pr_time_sec")
        out.append({**a, "pr_time_sec": best, "position": sorted(same).index(a["time_sec"]) + 1 if a["time_sec"] in same else None,
                    "of": len(same), "rows": _rows(series, a, t0)})
    return out


def _rows(series: list, a: dict, t0) -> list | None:
    if not series or t0 is None or not a.get("started_at") or not a.get("ended_at"):
        return None
    lo, hi = (E.ts_ms(a["started_at"]) - t0) / 1000, (E.ts_ms(a["ended_at"]) - t0) / 1000
    idx = [i for i, r in enumerate(series) if lo <= r[6] <= hi]
    return [idx[0], idx[-1]] if idx else None


def detail(db: dict, s: dict, age=None) -> dict:
    """Everything the ride's page shows, in one read."""
    tps = T.load(s["id"])
    geo = [p for p in tps if p.get("lat") is not None and p.get("ts")]
    series = E.thin(_series(geo), SERIES_POINTS)
    gaps = E.find_gaps(tps)
    return {
        "series": series,
        "route": E.thin([[p["lat"], p["lng"], p.get("altitude_m")] for p in geo], ROUTE_POINTS),
        "stats": E.compute_session_stats(tps), "splits": E.compute_session_splits(tps, 1),
        "laps": s.get("laps") or [], "zones": zones_of(tps, age),
        "attempts": _attempts(db, s, series),
        "gaps": [{"gap_sec": g["gap_sec"], "idx": g["idx"]} for g in gaps],
        "reconstructed_count": sum(1 for p in tps if p.get("source") == "reconstructed"),
        "trackpoint_count": len(tps),
    }
