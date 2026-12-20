"""Recording a ride: the sensor samples of the screen that owns it become figures and trackpoints (V2-901).

The source app ran this pipeline in the browser on every GPS fix. Here the samples come from the device bridge in
batches (`ctx.device().activity()`), and a locked phone hands over minutes of them at once, so the pipeline runs
in `data.py`, sample by sample in their own time order, and gives the same result however they were batched:

- a fix worse than 30 m (20 m while the GPS calibrates) is dropped, and so is one implying over 80 km/h;
- speed = the haversine speed over a rolling 6-second window blended 60/40 with the GPS's own speed, low-passed
  (0.65 old / 0.35 new), under 1 km/h is 0, capped at 80;
- the first 5 s (the countdown) and 2 s more only calibrate: nothing counts, the window starts again after them;
- distance grows by steps between 1 m and 500 m, and not while paused; a pause is an interval of TIME, so a batch
  that arrives after a pause is judged by when each sample was taken, not by when it arrived;
- a gap over 30 s between fixes is a blackout: the stretch is rebuilt along real roads (OSRM) as reconstructed
  trackpoints, or, failing that, counted as a straight line within a sanity cap — and counted only once (the source
  also added the direct step between the two fixes on top of it);
- a trackpoint is kept every 5 s (in the ride's own file) with the heart rate and altitude of that moment;
- auto-pause (an option of the ride, read at its start): standing still (the raw speed under 1 km/h) for 10 s opens
  a pause that starts at the 10th second, and moving again (3 km/h) closes it — an interval of TIME like his own
  pauses, judged by when each fix was taken; a pause he made himself never closes by moving;
- a lap is a mark in time; what each lap covered is worked out at the save from the trackpoints and the pauses, so
  a batch that arrives after the mark still lands in the right lap;
- a ride that has received nothing for 10 min is unfinished: saving it ends it at its last sample, not at the tap.
"""
from __future__ import annotations

import math

from . import engine as E
from . import ghost as G
from . import net

COUNTDOWN_S = 5
WARMUP_AFTER_S = 2
PERSIST_EVERY_MS = 5000
BUF_MS = 6000
ACC_WARMUP_M = 20
ACC_RIDE_M = 30
OUTLIER_KMH = 80
CAP_KMH = 80
ALPHA = 0.65
HR_FRESH_MS = 15000
ROUTE_STEP_M = 8            # the live map's trace keeps a point every few metres
ROUTE_MAX = 1500
AUTO_STILL_MS = 10_000      # auto-pause: standing still this long opens a pause...
AUTO_STILL_KMH = 1.0        # ...still is under this raw speed...
AUTO_MOVE_KMH = E.MOVING_KMH  # ...and moving (`engine.MOVING_KMH`, the one number of «moving») closes it
FIX_STALE_S = 15            # an older fix is not «now»: the speed is not shown
UNFINISHED_S = 600          # nothing received for this long: a save from another screen ends it at its last sample
BATCH_MAX = 500             # the most samples one call takes; more is refused whole (the screen sends pieces)
# Still ends (§12.10): a stretch is still when in every minute of it he ends under STILL_NET_M from where that minute
# began — NET distance, never the path (GPS drift walks, it does not travel); 1.8 km/h, under a walk and over any
# drift, read from time and position only, so it holds for any recorder and an imported ride with no speed. A minute
# is also the least that is cut (a short wait at the start is not a trimmed ride).
STILL_WINDOW_S = 60
STILL_NET_M = 30


def new_ride(ride_id: int, now_ms: float, zone_min, zone_max, owner=None, auto_pause: bool = False) -> dict:
    start = now_ms + COUNTDOWN_S * 1000
    return {
        "id": ride_id, "created_ms": now_ms, "started_ms": start, "started_at": E.iso(start),
        "countdown_until_ms": start, "warmup_until_ms": start + WARMUP_AFTER_S * 1000,
        "owner": owner, "last_of": {}, "hr_zone_min": zone_min, "hr_zone_max": zone_max,
        "pauses": [], "was_paused": False, "buf": [], "buf_reset": False,
        "last_disp_speed": 0.0, "speed": 0.0, "max_speed": 0.0, "distance_km": 0.0, "moving_s": 0.0, "moving_km": 0.0,
        "last_lat": None, "last_lng": None, "last_acc": None, "altitude": None, "baro": None, "hr": None,
        "last_saved_ms": 0, "route": [], "n_tps": 0, "start_lat": None, "start_lng": None,
        "reconstructed": 0, "events": [], "ev_n": 0, "ghost": G.new_state(),
        "auto_pause": bool(auto_pause), "still_since": None, "laps": [], "last_t": None,
    }


def paused_at(cur: dict, t_ms: float) -> bool:
    return any(p[0] <= t_ms and (p[1] is None or t_ms < p[1]) for p in cur.get("pauses") or [])


def is_paused(cur: dict) -> bool:
    ps = cur.get("pauses") or []
    return bool(ps) and ps[-1][1] is None


def elapsed_s(cur: dict, now_ms: float) -> int:
    """Riding time: from the end of the countdown, without the pauses. A pause counts only what of it lies before
    `now_ms` (one that begins later counts nothing — it once counted negative, hidden while every pause was later)."""
    if now_ms <= cur["started_ms"]:
        return 0
    paused = sum(max(0, min(p[1] if p[1] is not None else now_ms, now_ms) - max(p[0], cur["started_ms"]))
                 for p in cur.get("pauses") or [])
    return max(0, E.jround((now_ms - cur["started_ms"] - paused) / 1000))


def fix_age_s(cur: dict, now_ms: float):
    """Seconds since the last GPS fix was taken (None before the first)."""
    la = cur.get("last_acc")
    return max(0, E.jround((now_ms - la[0]) / 1000)) if la else None


def still(cur: dict) -> bool:
    """The last fix was already about nothing (under the speed that ends an auto-pause). A phone that does not move
    sends no position, so silence after it is STANDING; silence after a moving fix is lost GPS."""
    k = cur.get("last_kmh")
    return k is not None and k < AUTO_MOVE_KMH


def idle_s(cur: dict, now_ms: float) -> int:
    """Seconds since the last sample of any kind was taken (since the start when none came)."""
    return max(0, E.jround((now_ms - (cur.get("last_t") or cur["started_ms"])) / 1000))


def end_ms(cur: dict, now_ms: float, caller: str = "") -> float:
    """Where a save ends the ride: now, or its last sample when it is unfinished («save what there is»).

    Silence alone is not «unfinished»: a locked phone holds its samples and sends them in one batch. The ride is cut
    at its data only when a SCREEN that is not the one recording it saves it after UNFINISHED_S of nothing; its
    owner has flushed before it saves, and a save with no screen behind it (the voice) keeps the wall clock."""
    last = max(float(cur.get("last_t") or 0), float((cur.get("last_acc") or [0])[0]))
    cut = last and caller and caller != cur.get("owner") and idle_s(cur, now_ms) > UNFINISHED_S
    return last if cut else max(now_ms, last)


def is_auto_paused(cur: dict) -> bool:
    """The pause running now is the recorder's own (moving ends it), not his."""
    ps = cur.get("pauses") or []
    return bool(ps) and ps[-1][1] is None and ps[-1][2:] == ["auto"]


def claim_pause(cur: dict) -> None:
    """He says «pause» while auto-paused: the pause becomes his, and moving no longer ends it."""
    if is_auto_paused(cur):
        del cur["pauses"][-1][2:]


def lap(cur: dict, t_ms: float) -> int:
    """Close the lap running now and open the next one; returns the number of the lap that closed."""
    cur.setdefault("laps", []).append(t_ms)
    G._event(cur, "lap", n=len(cur["laps"]))
    return len(cur["laps"])


def lap_live(cur: dict, now_ms: float) -> dict | None:
    """The lap running now, for the screen: its number and its riding time (None before the first mark)."""
    laps = cur.get("laps") or []
    if not laps:
        return None
    return {"n": len(laps) + 1, "elapsed_s": max(0, elapsed_s(cur, now_ms) - elapsed_s(cur, laps[-1]))}


def km_at(tps: list, t: float) -> float:
    """The recorder's running distance at an instant: the last stored fix at or before it (laps and trims read it)."""
    before = [tp.get("distance_km") or 0 for tp in tps if tp.get("ts") and tp.get("source") == "gps" and E.ts_ms(tp["ts"]) <= t]
    return before[-1] if before else 0.0


def laps_of(cur: dict, tps: list, end: float) -> list:
    """What each lap covered, worked out at the save: riding time without the pauses, distance from the trackpoints."""
    marks = [m for m in cur.get("laps") or [] if cur["started_ms"] < m < end]
    if not marks:
        return []
    out, bounds = [], [cur["started_ms"], *marks, end]
    for i in range(1, len(bounds)):
        a, b = bounds[i - 1], bounds[i]
        out.append({"n": i, "duration_sec": elapsed_s(cur, b) - elapsed_s(cur, a),
                    "distance_km": E.jround(km_at(tps, b) - km_at(tps, a), 3)})
    return out


def _auto(cur: dict, t: float, raw_kmh: float, paused: bool) -> None:
    """Auto-pause: still for AUTO_STILL_MS opens a pause at that instant; moving closes the pause it opened."""
    ps = cur.setdefault("pauses", [])
    if paused:
        if is_auto_paused(cur) and raw_kmh >= AUTO_MOVE_KMH:
            ps[-1][1], cur["still_since"] = t, None
            G._event(cur, "auto_resume")
        return
    if raw_kmh >= AUTO_STILL_KMH:
        cur["still_since"] = None
        return
    if cur.get("still_since") is None:
        cur["still_since"] = t
    at = cur["still_since"] + AUTO_STILL_MS
    if t >= at and (not ps or (ps[-1][1] is not None and ps[-1][1] <= at)):
        ps.append([at, None, "auto"])
        G._event(cur, "auto_pause")


def hr_now(cur: dict, t_ms: float):
    h = cur.get("hr")
    return h[1] if h and 0 <= t_ms - h[0] <= HR_FRESH_MS else None


def _keep_route(cur: dict, lat: float, lng: float) -> None:
    r = cur["route"]
    if r and E.dist_meters(r[-1][0], r[-1][1], lat, lng) < ROUTE_STEP_M:
        return
    r.append([round(lat, 6), round(lng, 6)])
    if len(r) > ROUTE_MAX:
        cur["route"] = r[::2] + ([r[-1]] if len(r) % 2 == 0 else [])   # thin it, always keeping where he is


def _gap(cur: dict, frm: dict, to: dict, gap_s: float, out: list, can_route: bool) -> bool:
    """A blackout: rebuild the stretch along real roads; else a straight line within a sanity cap. Returns whether
    the router was called (one routed gap per batch keeps the action inside its budget)."""
    rt = net.route(frm, to) if can_route else None
    if rt and rt.get("coordinates"):
        virt = E.interpolate_trackpoints(frm, to, rt["coordinates"])
        out.extend(virt)
        cur["reconstructed"] = int(cur.get("reconstructed") or 0) + len(virt)
        km = (rt.get("distance_m") or 0) / 1000
        if 0 < km < 50:
            cur["distance_km"] += km
        for c in rt["coordinates"]:
            _keep_route(cur, c[1], c[0])
        G._event(cur, "gap_rebuilt", km=E.jround(km, 2), points=len(virt), gap_sec=E.jround(gap_s))
    else:
        km = E.haversine_km(frm["lat"], frm["lng"], to["lat"], to["lng"])
        if E.counted(km, gap_s):
            cur["distance_km"] += km
            G._event(cur, "gap_straight", km=E.jround(km, 2), gap_sec=E.jround(gap_s))
    return can_route


def readable(s) -> bool:
    """A sample the recorder can read: a kind and a finite time. Anything else is skipped and counted by the door."""
    t = s.get("t") if isinstance(s, dict) else None
    return isinstance(s, dict) and isinstance(s.get("kind"), str) and isinstance(t, (int, float)) and math.isfinite(t)


def take(cur: dict, samples: list, segments: list, pr_paths: dict | None = None) -> tuple[int, list]:
    """Feed a batch of samples. Returns (how many were new, the trackpoints to append to the ride's file)."""
    out: list = []
    taken = 0
    routed = False
    # «Already taken» is a fact about the RIDE, never a counter of the process that sent it: per kind, a sample is
    # new when its time is after the last one taken of that kind. A piece sent twice counts once, and a phone app
    # started again (its counter back at 1) is still heard.
    last = cur.setdefault("last_of", {})
    for s in sorted((x for x in samples or [] if isinstance(x, dict)), key=lambda x: (x.get("t") or 0)):
        kind, t = s.get("kind"), float(s.get("t") or 0)
        # A native drain can span recordings. Countdown samples belong to this ride too.
        if t < cur.get("created_ms", 0) or t <= float(last.get(kind, -1)):
            continue
        last[kind] = t
        taken += 1
        cur["last_t"] = max(float(cur.get("last_t") or 0), t)
        if kind == "heart_rate":
            bpm = s.get("bpm")
            if isinstance(bpm, (int, float)) and 20 <= bpm <= 250:
                cur["hr"] = [t, int(bpm)]
        elif kind == "altitude":
            if isinstance(s.get("relative_m"), (int, float)):
                cur["baro"] = float(s["relative_m"])
        elif kind == "location":
            routed = _location(cur, s, t, out, segments, pr_paths, routed) or routed
    cur["n_tps"] = int(cur.get("n_tps") or 0) + len(out)
    return taken, out


def _location(cur, s, t, out, segments, pr_paths, routed) -> bool:
    lat, lng = s.get("lat"), s.get("lon", s.get("lng"))
    if not isinstance(lat, (int, float)) or not isinstance(lng, (int, float)):
        return False
    lat, lng = float(lat), float(lng)
    raw = s.get("speed_mps")
    raw = float(raw) if isinstance(raw, (int, float)) and raw >= 0 else None
    alt = s.get("altitude_m")
    alt = float(alt) if isinstance(alt, (int, float)) else cur.get("baro")
    acc = s.get("accuracy_m")
    acc = float(acc) if isinstance(acc, (int, float)) else None

    in_countdown = t < cur["countdown_until_ms"]
    in_warmup = in_countdown or t < cur["warmup_until_ms"]
    if not in_countdown and not cur.get("buf_reset"):
        cur["buf"], cur["last_disp_speed"], cur["buf_reset"] = [], 0.0, True   # calibration samples do not count
    if acc is not None and acc > (ACC_WARMUP_M if in_warmup else ACC_RIDE_M):
        return False
    paused = paused_at(cur, t)
    if cur.get("was_paused") and not paused:
        cur["buf"] = []                                  # a clean window after a pause: no «jump» on resume
    cur["was_paused"] = paused
    buf = cur["buf"]
    if buf:
        lt = buf[-1]
        d_sec = (t - lt[0]) / 1000
        if d_sec > 0 and (E.haversine_km(lt[1], lt[2], lat, lng) / d_sec) * 3600 > OUTLIER_KMH:
            return False                                 # the GPS jumped
    buf.append([t, lat, lng, raw, acc])
    while buf and buf[0][0] < t - BUF_MS:
        buf.pop(0)
    if in_warmup:
        return False

    smoothed = None
    if len(buf) >= 3:
        d_km = sum(E.haversine_km(buf[i - 1][1], buf[i - 1][2], buf[i][1], buf[i][2]) for i in range(1, len(buf)))
        d_sec = (buf[-1][0] - buf[0][0]) / 1000
        if d_sec > 0:
            hk = (d_km / d_sec) * 3600
            smoothed = raw * 3.6 * 0.6 + hk * 0.4 if raw is not None else hk
    elif raw is not None:
        smoothed = raw * 3.6
    if smoothed is None:
        return False
    smoothed = 0.0 if smoothed < 1.0 else min(smoothed, CAP_KMH)
    cur["last_kmh"] = raw * 3.6 if raw is not None else smoothed
    if cur.get("auto_pause"):
        _auto(cur, t, raw * 3.6 if raw is not None else smoothed, paused)
        paused = paused_at(cur, t)
    filtered = (cur.get("last_disp_speed") or 0) * ALPHA + smoothed * (1 - ALPHA)
    cur["last_disp_speed"] = filtered
    speed = E.jround(filtered, 2)

    called = gap = False
    la = cur.get("last_acc")
    if not paused and la:
        g = (t - la[0]) / 1000
        if g > E.GAP_THRESHOLD_SEC:
            gap = True
            called = _gap(cur, {"lat": la[1], "lng": la[2], "ts": E.iso(la[0])}, {"lat": lat, "lng": lng, "ts": E.iso(t)},
                          g, out, not routed)
    # The stretch across a blackout is counted ONCE, by the gap (the source also added this direct step: a double count).
    if not paused and not gap and cur.get("last_lat") is not None:
        km = E.haversine_km(cur["last_lat"], cur["last_lng"], lat, lng)
        if E.counted(km, (t - la[0]) / 1000):            # `engine.counted`: the one rule `moving` and the stats read
            cur["distance_km"] += km
    cur["last_lat"], cur["last_lng"] = lat, lng
    cur["last_acc"] = [t, lat, lng]
    if cur.get("start_lat") is None:
        cur["start_lat"], cur["start_lng"] = lat, lng
    if not paused:
        _keep_route(cur, lat, lng)
    cur["speed"] = 0.0 if paused else speed
    if not paused and speed > cur["max_speed"]:
        cur["max_speed"] = speed
    if alt is not None:
        cur["altitude"] = alt
    if not paused:
        G.aside("tick", lambda: G.tick(cur, segments, lat, lng, t, pr_paths), ride=cur["id"])   # never costs the fix its place in the ride
    if not cur["last_saved_ms"] or t - cur["last_saved_ms"] > PERSIST_EVERY_MS:
        cur["last_saved_ms"] = t
        out.append({"ts": E.iso(t), "lat": lat, "lng": lng, "speed_kmh": speed, "heart_rate": hr_now(cur, t),
                    "distance_km": E.jround(cur["distance_km"], 3), "altitude_m": alt, "accuracy_m": acc,
                    "source": "gps"})
    return called


def timeline(cur: dict, end: float) -> dict:
    """What the save keeps of the ride's clock, so its figures can be worked out again from it (a trim): its start
    and end, the pauses (closed at the end), the lap marks, and the recorder's own totals (distance over every fix,
    top speed). Written ONCE at the save; nothing per batch."""
    end = int(end)
    return {"started_ms": int(cur["started_ms"]), "ended_ms": end,
            "pauses": [[int(p[0]), end if p[1] is None else int(p[1]), *p[2:]] for p in cur.get("pauses") or [] if p[0] < end],
            "laps": [int(m) for m in cur.get("laps") or [] if cur["started_ms"] < m < end],
            "distance_km": E.jround(cur["distance_km"], 3), "max_speed": cur["max_speed"]}


def figures(tl: dict, tps: list, moving_sec=None, moving_km=None) -> dict:
    """The ride's figures — the ONE arithmetic of a save and of a trim: time without the pauses, distance, moving time
    (`engine.moving_time` over the track, never over the clock), the average over it, top speed, and each lap."""
    end = tl["ended_ms"]
    sec, dist = elapsed_s(tl, end), tl["distance_km"]
    avg = E.avg_kmh(moving_km, moving_sec)                      # the moving steps' km over their seconds
    moving_sec = min(moving_sec, sec) if moving_sec else None   # inside the clock; none moving says None, never 0
    return {"duration_sec": sec, "distance_km": dist, "moving_sec": moving_sec,
            "avg_speed_kmh": avg, "max_speed_kmh": tl["max_speed"], "laps": laps_of(tl, tps, end)}


def still_ends(tps: list, start_ms: float | None = None, end_ms: float | None = None) -> tuple[float | None, float | None] | None:
    """The stretch to KEEP between a ride's still ends (from_ms, to_ms; an end not cut is None; None when nothing is).
    Minutes over its CLOCK (`start_ms`..`end_ms`) from each end inward; a still phone sends no fix, so the first and last
    fix stand for the time before and after them. A minute MOVED when he ends it 30 m or more from where it began, or
    two fixes in a row inside it are that far (out and back is riding; one spike is not). Never raises (notes.md L0b)."""
    pts = sorted(((E.ts_ms(p["ts"]), p["lat"], p["lng"]) for p in tps
                  if p.get("ts") and isinstance(p.get("lat"), (int, float)) and isinstance(p.get("lng"), (int, float))))
    if not pts:
        return None
    t0 = pts[0][0] if start_ms is None else min(start_ms, pts[0][0])
    t1 = pts[-1][0] if end_ms is None else max(end_ms, pts[-1][0])
    win, far = STILL_WINDOW_S * 1000, STILL_NET_M / 1000

    def at(t):                                           # the position at an instant: the last fix at or before it
        return next((p for p in reversed(pts) if p[0] <= t), pts[0])

    def away(a, p):
        return E.haversine_km(a[1], a[2], p[1], p[2]) >= far

    def moved(a, b):
        p = at(a)
        out = [away(p, q) for q in pts if a < q[0] <= b]
        return away(p, at(b)) or any(x and y for x, y in zip(out, out[1:]))

    n = int((t1 - t0) // win)
    first = next((k for k in range(n) if moved(t0 + k * win, t0 + (k + 1) * win)), None)
    if first is None:
        return None
    last = next((k for k in range(n) if moved(t1 - (k + 1) * win, t1 - k * win)), 0)
    a, b = (t0 + first * win) if first else None, (t1 - last * win) if last else None
    if (a is None and b is None) or (a is not None and b is not None and b - a < win):
        return None                                      # nothing to cut, or the ends overlap: in doubt, nothing
    return a, b
