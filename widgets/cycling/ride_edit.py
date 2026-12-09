"""Cycling — what changes a saved ride's track (V2-961 P4b): trim its start or end, and its track as a GPX file.

A trim speaks in TIME, never in row indexes (the series is thinned): how many seconds go from the start (after the
ride's first point) and from the end (before its last point) — the way a cut is said («the first two minutes», «the
last three»); the page's marks are the same seconds, its series' `t`. It cuts the ride's timeline (start, end, pauses, lap marks, distance) and its trackpoints, keeps
the original track once beside it (`<id>.orig.jsonl`, never overwritten by a second trim) and the original timeline
once in the ride, then runs the SAVE's own arithmetic again (`actions._derive`: figures, laps, stats, segment times).
A ride saved before the timeline was kept cannot be trimmed: its pauses are not known, and it says so.

After a trim the top speed is the highest stored sample (one every 5 s) between the cuts: the recorder's own top
speed was taken over every fix and is kept only when nothing was cut.
"""
from __future__ import annotations

from xml.sax.saxutils import escape

from . import engine as E, ride_page as RP, segments as SG, tracks as T

MIN_RIDE_S = 60                     # a trim leaves at least this much of the ride


def _km_at(tps: list, t: float) -> float:
    """The recorder's running distance at an instant: the last stored fix at or before it."""
    before = [p.get("distance_km") or 0.0 for p in tps if p.get("source") == "gps" and p.get("ts") and E.ts_ms(p["ts"]) <= t]
    return before[-1] if before else 0.0


def cut(tl: dict, tps: list, cut_start_s: float, cut_end_s: float) -> tuple[dict, list] | str:
    """The ride's timeline and trackpoints without `cut_start_s` seconds after its first point and `cut_end_s` before
    its last one; an error word when the cut leaves nothing to keep."""
    t0, t1 = RP.t0_ms(tps), RP.t0_ms(tps[::-1])      # its first and its last located point
    if t0 is None:
        return "no_track"
    a = max(tl["started_ms"], t0 + cut_start_s * 1000) if cut_start_s > 0 else tl["started_ms"]
    b = min(tl["ended_ms"], t1 - cut_end_s * 1000) if cut_end_s > 0 else tl["ended_ms"]
    if a <= tl["started_ms"] and b >= tl["ended_ms"]:
        return "nothing_to_cut"
    if b - a < MIN_RIDE_S * 1000:
        return "too_short"
    base, top = _km_at(tps, a), tl["distance_km"] if b >= tl["ended_ms"] else _km_at(tps, b)
    kept = [{**p, "distance_km": E.jround(max(0.0, (p.get("distance_km") or 0) - base), 3)} if p.get("distance_km") is not None else p
            for p in tps if p.get("ts") and a <= E.ts_ms(p["ts"]) <= b]
    speeds = [p["speed_kmh"] for p in kept if p.get("source") == "gps" and p.get("speed_kmh") is not None]
    a, b = int(a), int(b)
    return {"started_ms": a, "ended_ms": b,
            "pauses": [[max(p[0], a), min(p[1], b), *p[2:]] for p in tl.get("pauses") or [] if p[1] > a and p[0] < b],
            "laps": [m for m in tl.get("laps") or [] if a < m < b],
            "distance_km": E.jround(max(0.0, top - base), 3), "max_speed": max(speeds) if speeds else 0.0}, kept


def trim(db: dict, sess: dict, cut_start_s: float, cut_end_s: float, derive) -> dict:
    """Cut a saved ride and work its figures, laps and segment times out again; `derive` is the save's own."""
    tl = sess.get("timeline")
    if not tl:
        return {"ok": False, "error": "saved_before_trim", "note": "this ride was saved before its pauses were kept"}
    tps = T.load(sess["id"])
    got = cut(tl, tps, cut_start_s, cut_end_s)
    if isinstance(got, str):
        return {"ok": False, "error": got}
    new_tl, kept = got
    T.keep_original(sess["id"])
    sess.setdefault("timeline_orig", tl)
    T.rewrite(sess["id"], kept)
    first = next((p for p in kept if p.get("lat") is not None), None)
    sess.update(timeline=new_tl, start_lat=first and first["lat"], start_lng=first and first["lng"])
    SG.drop_session_attempts(db, sess["id"])     # its old times leave first; the cut ride is ranked again
    res = derive(db, sess)
    return {"ok": True, "trimmed": sess["id"], "duration_sec": sess.get("duration_sec"),
            "distance_km": sess.get("distance_km"), "segments_passed": len(res["passes"]),
            "prs": sum(1 for x in res["passes"] if x.get("isPr"))}


def gpx(sess: dict, name: str) -> str:
    """The ride's FULL track (every stored point, not the page's thinned series) as GPX 1.1."""
    pts = [p for p in T.load(sess["id"]) if p.get("lat") is not None and p.get("ts")]
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<gpx version="1.1" creator="zaelar-cycling" xmlns="http://www.topografix.com/GPX/1/1" '
           'xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1">',
           f"<trk><name>{escape(name)}</name><type>cycling</type><trkseg>"]
    for p in pts:
        ele = f"<ele>{p['altitude_m']}</ele>" if p.get("altitude_m") is not None else ""
        hr = (f"<extensions><gpxtpx:TrackPointExtension><gpxtpx:hr>{int(p['heart_rate'])}</gpxtpx:hr>"
              "</gpxtpx:TrackPointExtension></extensions>") if p.get("heart_rate") else ""
        out.append(f'<trkpt lat="{p["lat"]}" lon="{p["lng"]}">{ele}<time>{escape(str(p["ts"]))}</time>{hr}</trkpt>')
    out.append("</trkseg></trk></gpx>")
    return "\n".join(out)
