"""Cycling — what changes a saved ride's track (V2-961 P4b): trim its start or end, and its track as a GPX file.

A trim speaks in TIME, never in row indexes (the series is thinned): the stretch to KEEP, `from_s` to `to_s`, in
seconds on the ride's CLOCK (pauses out: its `duration_sec`, the page's series' `t`; the ride's time said and shown
is its moving time, a different figure); a negative value counts back from the end. Every way a cut is said is a copy, never a sum («the first two
minutes» from_s 120, «the last ten» from_s −600, «minutes 3 to 13» 180 and 780). `at` turns those seconds into an
instant, the inverse of `recorder.elapsed_s`. Measured by text: a cut counted on the wall clock, a length nothing
else shows, was cut wrong from the clock the model had in mind. It cuts the ride's timeline (start, end, pauses, lap marks, distance) and its trackpoints, keeps
the original track once beside it (`<id>.orig.jsonl`, never overwritten by a second trim) and the original timeline
once in the ride (`restore` puts both back and removes them), then runs the SAVE's own arithmetic again (`actions._derive`: figures, laps, stats, segment times).
A ride saved before the timeline was kept gets one when it is first cut (`made`): start and end from its row, its
laps' marks, no pauses (none are known, and the result says so); its row as it was is kept once beside the original
track, so `restore` gives it back unchanged. The still ends (§12.10, `recorder.still_ends`) are cut by this same trim,
at every save and by `trim_ride {still: true}`.

After a trim the top speed is the highest stored sample (one every 5 s) between the cuts: the recorder's own top
speed was taken over every fix and is kept only when nothing was cut.
"""
from __future__ import annotations

from xml.sax.saxutils import escape

from . import engine as E, recorder as R, ride_page as RP, segments as SG, tracks as T

MIN_RIDE_S = 60                     # a trim leaves at least this much riding
# How the stretch is given, said with every refusal about it and in the widget's read; the examples live once, in the
# act's description.
SAY = ("from_s and to_s: the stretch to keep, in seconds on the ride's clock (its duration_sec, pauses out); a negative "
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


def made(sess: dict) -> dict | None:
    """A timeline for a ride saved without one: its clock from its row, its laps' marks, no pauses (not known)."""
    if not sess.get("started_at") or not sess.get("ended_at"):
        return None
    a, marks, t = int(E.ts_ms(sess["started_at"])), [], 0
    for lap in (sess.get("laps") or [])[:-1]:
        t += (lap.get("duration_sec") or 0) * 1000
        marks.append(a + int(t))
    return {"started_ms": a, "ended_ms": int(E.ts_ms(sess["ended_at"])), "pauses": [], "laps": marks,
            "distance_km": sess.get("distance_km") or 0.0, "max_speed": sess.get("max_speed_kmh") or 0.0, "made": True}


def outside(tl: dict, from_s, to_s) -> dict | None:
    """A bound that is not inside the ride is refused, never clamped in silence (counting back included)."""
    total = R.elapsed_s(tl, tl["ended_ms"])
    if any(s is not None and abs(s) >= total for s in (from_s, to_s)):
        return {"ok": False, "error": "outside_ride", "length": hms(total), "how": SAY}
    return None


def span(sess: dict, tl: dict, tps: list | None, from_s, to_s, still: bool) -> tuple[float, float]:
    """The two instants a trim keeps: its still ends' stretch, or the seconds he gave."""
    if not still:
        return stretch(tl, from_s, to_s)
    se = R.still_ends(T.load(sess["id"]) if tps is None else tps, tl["started_ms"], tl["ended_ms"]) or (None, None)
    return max(se[0] or tl["started_ms"], tl["started_ms"]), min(se[1] or tl["ended_ms"], tl["ended_ms"])


def dry(sess: dict, still: bool) -> dict | None:
    """The refusal a still cut WOULD get, read before any question is asked: nothing to cut is said dry."""
    tl = sess.get("timeline") or made(sess)
    if not tl:
        return {"ok": False, "error": "no_clock"}
    a, b = span(sess, tl, None, None, None, still)
    return {"ok": False, "error": "nothing_to_cut"} if a <= tl["started_ms"] and b >= tl["ended_ms"] else None


def said(sess: dict, from_s: float | None, to_s: float | None, still: bool = False) -> dict:
    """The blanks of a trim's question, from the SAME instants the cut takes and in the figure the page shows: the
    stretch kept and the ride's length, both on its clock («32:00–42:00», «42:07»)."""
    tl = sess.get("timeline") or made(sess)
    if not tl or (not still and outside(tl, from_s, to_s)):
        return {}
    a, b = span(sess, tl, None, from_s, to_s, still)
    out = {"kept": f"{hms(R.elapsed_s(tl, a))}–{hms(R.elapsed_s(tl, b))}", "length": hms(R.elapsed_s(tl, tl["ended_ms"]))}
    if tl.get("made"):                                   # its pauses are not known: its clock runs start to end,
        out.update(had=hms(sess.get("duration_sec") or 0), will=hms((b - a) / 1000))   # so both figures are said
    return out


def cut(tl: dict, tps: list, a: float, b: float) -> tuple[dict, list] | str:
    """The ride's timeline and trackpoints between two instants; an error word when the cut leaves nothing to keep."""
    if RP.t0_ms(tps) is None:
        return "no_track"
    a, b = max(a, tl["started_ms"]), min(b, tl["ended_ms"])
    if a <= tl["started_ms"] and b >= tl["ended_ms"]:
        return "nothing_to_cut"
    if R.elapsed_s(tl, b) - R.elapsed_s(tl, a) < MIN_RIDE_S:
        return "too_short"
    base, top = R.km_at(tps, a), tl["distance_km"] if b >= tl["ended_ms"] else R.km_at(tps, b)
    kept = [{**tp, "distance_km": E.jround(max(0.0, (tp.get("distance_km") or 0) - base), 3)} if tp.get("distance_km") is not None else tp
            for tp in tps if tp.get("ts") and a <= E.ts_ms(tp["ts"]) <= b]
    speeds = [tp["speed_kmh"] for tp in kept if tp.get("source") == "gps" and tp.get("speed_kmh") is not None]
    a, b = int(a), int(b)
    return {**({"made": True} if tl.get("made") else {}), "started_ms": a, "ended_ms": b,
            "pauses": [[max(p[0], a), min(p[1], b), *p[2:]] for p in tl.get("pauses") or [] if p[1] > a and p[0] < b],
            "laps": [m for m in tl.get("laps") or [] if a < m < b],
            "distance_km": E.jround(max(0.0, top - base), 3), "max_speed": max(speeds) if speeds else 0.0}, kept


def trim(db: dict, sess: dict, from_s: float | None, to_s: float | None, derive, still: bool = False) -> dict:
    """Cut a saved ride and work its figures, laps and segment times out again; `derive` is the save's own. `still`:
    the stretch is the one between its still ends (`recorder.still_ends`), from where he starts moving to where he
    stops. A refused trim keeps nothing (not even a made timeline)."""
    tl = sess.get("timeline") or made(sess)
    if not tl:
        return {"ok": False, "error": "no_clock"}             # no start or end on its row: nothing to read a cut on
    tps = T.load(sess["id"])
    bad = None if still else outside(tl, from_s, to_s)
    if bad:
        return bad
    got = cut(tl, tps, *span(sess, tl, tps, from_s, to_s, still))
    if isinstance(got, str):
        return {"ok": False, "error": got}
    new_tl, kept = got
    total = R.elapsed_s(tl, tl["ended_ms"])
    stretch_said = {"kept": f"{hms(R.elapsed_s(tl, new_tl['started_ms']))}–{hms(R.elapsed_s(tl, new_tl['ended_ms']))}",
                    "length": hms(total)}                    # before the cut: the stretch kept, of the length he had
    T.keep_original(sess["id"])
    if not sess.get("timeline"):
        sess.setdefault("row_orig", {k: v for k, v in sess.items() if k != "row_orig"})
    sess.setdefault("timeline_orig", tl)
    T.rewrite(sess["id"], kept)
    out = _rederive(db, sess, new_tl, kept, derive, trimmed=sess["id"])   # the length said is the one it has NOW
    was = hms(sess["row_orig"].get("duration_sec") or 0) if tl.get("made") else stretch_said["length"]   # the clock it HAD
    out = {**out, **stretch_said, "was": was, "length": hms(sess.get("duration_sec") or 0), "undo": "restore_ride"}
    if still:                                                 # said in figures, on the ride's clock
        out["still_cut"] = {"start": hms((new_tl["started_ms"] - tl["started_ms"]) / 1000),
                            "end": hms((tl["ended_ms"] - new_tl["ended_ms"]) / 1000)}
    if tl.get("made"):
        out["pauses_unknown"] = "this ride was saved before its pauses were kept: its clock runs from its start to its end"
    return out


def moving(sess: dict) -> None:
    """A saved ride's moving time from its track (`engine.moving`, inside its timeline when it has one, never over its
    clock) and its average, the moving steps' km over their seconds; a ride with no track, or none of it moving, keeps
    its average and has None (the totals count its clock)."""
    tps = T.load(sess["id"])
    sec, km = E.moving(tps, sess.get("timeline")) if len(tps) > 1 else (0.0, 0.0)
    mv = E.jround(min(sec, sess.get("duration_sec") or 1e12)) if sec else None
    sess["moving_sec"] = mv or None
    if mv:
        sess["avg_speed_kmh"] = E.avg_kmh(km, sec)


def restore(db: dict, sess: dict, derive) -> dict:
    """The way back: the ride as it was saved (its original track and timeline), worked out by the same `derive`; both
    originals leave. Twice is harmless: the second time there is nothing to restore."""
    tl = sess.get("timeline_orig")
    if not tl or not T.restore_original(sess["id"]):
        return {"ok": False, "error": "nothing_to_restore"}
    row = sess.pop("row_orig", None)
    if row is not None:                                  # a ride that had no timeline: its row exactly as it was
        sess.clear()
        sess.update(row)
        moving(sess)                                     # its moving time by today's counting, never the kept one
        SG.drop_session_attempts(db, sess["id"])
        SG.process_session_segments(db, sess["id"], T.load)
        return {"ok": True, "restored": sess["id"], "duration_sec": sess.get("duration_sec"), "distance_km": sess.get("distance_km")}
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
