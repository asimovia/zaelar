"""Cycling — what changes a saved ride's track (V2-961 P4b): trim its start or end, and its track as a GPX file.

A trim speaks in TIME, never in row indexes (the series is thinned): the stretch to KEEP, `from_s` to `to_s`, in
seconds of RIDING (pauses out: the ride's `duration_sec`, the length every figure of it is said in, the page's series'
`t`); a negative value counts back from the end. Every way a cut is said is a copy, never a sum («the first two
minutes» from_s 120, «the last ten» from_s −600, «minutes 3 to 13» 180 and 780). `at` turns those seconds into an
instant, the inverse of `recorder.elapsed_s`. Measured by text: a cut counted on the wall clock, a length nothing
else shows, was cut wrong from the riding time the model had in mind. It cuts the ride's timeline (start, end, pauses, lap marks, distance) and its trackpoints, keeps
the original track once beside it (`<id>.orig.jsonl`, never overwritten by a second trim) and the original timeline
once in the ride (`restore` puts both back and removes them), then runs the SAVE's own arithmetic again (`actions._derive`: figures, laps, stats, segment times).
A ride saved before the timeline was kept cannot be trimmed: its pauses are not known, and it says so.

After a trim the top speed is the highest stored sample (one every 5 s) between the cuts: the recorder's own top
speed was taken over every fix and is kept only when nothing was cut.
"""
from __future__ import annotations

from xml.sax.saxutils import escape

from . import engine as E, recorder as R, ride_page as RP, segments as SG, tracks as T

MIN_RIDE_S = 60                     # a trim leaves at least this much riding
# How the stretch is given, said with every refusal about it and in the widget's read; the examples live once, in the
# act's description.
SAY = ("from_s and to_s: the stretch to keep, in seconds of riding (the ride's duration_sec, pauses out); a negative "
       "value counts back from its end; either may be left out")


def at(tl: dict, s: float, edge: str) -> float:
    """The instant `s` seconds of RIDING after the ride's start (negative: back from its end) — the inverse of
    `recorder.elapsed_s`. Walks the pauses: a start that falls on a pause lands after it, an end before it."""
    total = R.elapsed_s(tl, tl["ended_ms"])
    left, t = max(0.0, total + s if s < 0 else s) * 1000, tl["started_ms"]
    for p0, p1, *_ in sorted(tl.get("pauses") or []):
        p0, p1 = max(p0, t), min(p1, tl["ended_ms"])
        if p1 <= t:
            continue
        if t + left < p0 or (edge == "end" and t + left == p0):
            break
        left, t = left - (p0 - t), p1
    return min(t + left, tl["ended_ms"])


def stretch(tl: dict, from_s: float | None, to_s: float | None) -> tuple[float, float]:
    """The two instants a trim keeps between (None: the ride's start, its end)."""
    return (tl["started_ms"] if from_s is None else at(tl, from_s, "start"),
            tl["ended_ms"] if to_s is None else at(tl, to_s, "end"))


def hms(x) -> str:
    """Seconds as the page shows them (`fmtSec`): «42:07», «1:02:07» — every length said of a ride, to the second."""
    x = int(round(x or 0))
    return (f"{x // 3600}:{x % 3600 // 60:02d}" if x >= 3600 else f"{x // 60}") + f":{x % 60:02d}"


def said(sess: dict, from_s: float | None, to_s: float | None) -> dict:
    """The blanks of a trim's question, from the SAME instants the cut takes and in the figure the page shows: the
    stretch kept and the ride's length, both riding time («32:00–42:00», «42:07»)."""
    tl = sess.get("timeline")
    if not tl:
        return {}
    a, b = stretch(tl, from_s, to_s)
    return {"kept": f"{hms(R.elapsed_s(tl, a))}–{hms(R.elapsed_s(tl, b))}", "length": hms(R.elapsed_s(tl, tl["ended_ms"]))}


def cut(tl: dict, tps: list, from_s: float | None, to_s: float | None) -> tuple[dict, list] | str:
    """The ride's timeline and trackpoints between two instants of its riding time (`stretch`); an error word when the
    cut leaves nothing to keep."""
    if RP.t0_ms(tps) is None:
        return "no_track"
    a, b = stretch(tl, from_s, to_s)
    if a <= tl["started_ms"] and b >= tl["ended_ms"]:
        return "nothing_to_cut"
    if R.elapsed_s(tl, b) - R.elapsed_s(tl, a) < MIN_RIDE_S:
        return "too_short"
    base, top = R.km_at(tps, a), tl["distance_km"] if b >= tl["ended_ms"] else R.km_at(tps, b)
    kept = [{**tp, "distance_km": E.jround(max(0.0, (tp.get("distance_km") or 0) - base), 3)} if tp.get("distance_km") is not None else tp
            for tp in tps if tp.get("ts") and a <= E.ts_ms(tp["ts"]) <= b]
    speeds = [tp["speed_kmh"] for tp in kept if tp.get("source") == "gps" and tp.get("speed_kmh") is not None]
    a, b = int(a), int(b)
    return {"started_ms": a, "ended_ms": b,
            "pauses": [[max(p[0], a), min(p[1], b), *p[2:]] for p in tl.get("pauses") or [] if p[1] > a and p[0] < b],
            "laps": [m for m in tl.get("laps") or [] if a < m < b],
            "distance_km": E.jround(max(0.0, top - base), 3), "max_speed": max(speeds) if speeds else 0.0}, kept


def trim(db: dict, sess: dict, from_s: float | None, to_s: float | None, derive) -> dict:
    """Cut a saved ride and work its figures, laps and segment times out again; `derive` is the save's own."""
    tl = sess.get("timeline")
    if not tl:
        return {"ok": False, "error": "saved_before_trim", "note": "this ride was saved before its pauses were kept"}
    tps = T.load(sess["id"])
    got = cut(tl, tps, from_s, to_s)
    if isinstance(got, str):
        return {"ok": False, "error": got}
    new_tl, kept = got
    stretch_said = said(sess, from_s, to_s)          # before the cut: the stretch kept, of the length he had
    T.keep_original(sess["id"])
    sess.setdefault("timeline_orig", tl)
    T.rewrite(sess["id"], kept)
    out = _rederive(db, sess, new_tl, kept, derive, trimmed=sess["id"])   # the length said is the one it has NOW
    return {**out, **stretch_said, "was": stretch_said["length"], "length": hms(sess.get("duration_sec") or 0), "undo": "restore_ride"}


def restore(db: dict, sess: dict, derive) -> dict:
    """The way back: the ride as it was saved (its original track and timeline), worked out by the same `derive`; both
    originals leave. Twice is harmless: the second time there is nothing to restore."""
    tl = sess.get("timeline_orig")
    if not tl or not T.restore_original(sess["id"]):
        return {"ok": False, "error": "nothing_to_restore"}
    sess.pop("timeline_orig", None)
    return _rederive(db, sess, tl, T.load(sess["id"]), derive, restored=sess["id"])


def _rederive(db: dict, sess: dict, tl: dict, tps: list, derive, **said) -> dict:
    """A ride's track changed: its timeline and start follow, its old segment times leave, and the save's arithmetic runs."""
    first = next((tp for tp in tps if tp.get("lat") is not None), None)
    sess.update(timeline=tl, start_lat=first and first["lat"], start_lng=first and first["lng"])
    SG.drop_session_attempts(db, sess["id"])     # its old times leave first; the ride is ranked again
    res = derive(db, sess)
    return {"ok": True, **said, "duration_sec": sess.get("duration_sec"), "distance_km": sess.get("distance_km"),
            "segments_passed": len(res["passes"]), "prs": sum(1 for x in res["passes"] if x.get("isPr"))}


def gpx(sess: dict, name: str) -> str:
    """The ride's FULL track (every stored point, not the page's thinned series) as GPX 1.1."""
    pts = [tp for tp in T.load(sess["id"]) if tp.get("lat") is not None and tp.get("ts")]
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<gpx version="1.1" creator="zaelar-cycling" xmlns="http://www.topografix.com/GPX/1/1" '
           'xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1">',
           f"<trk><name>{escape(name)}</name><type>cycling</type><trkseg>"]
    for tp in pts:
        ele = f"<ele>{tp['altitude_m']}</ele>" if tp.get("altitude_m") is not None else ""
        hr = (f"<extensions><gpxtpx:TrackPointExtension><gpxtpx:hr>{int(tp['heart_rate'])}</gpxtpx:hr>"
              "</gpxtpx:TrackPointExtension></extensions>") if tp.get("heart_rate") else ""
        out.append(f'<trkpt lat="{tp["lat"]}" lon="{tp["lng"]}">{ele}<time>{escape(str(tp["ts"]))}</time>{hr}</trkpt>')
    out.append("</trkseg></trk></gpx>")
    return "\n".join(out)
