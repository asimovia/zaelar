"""How `ride.json` was made (kept so the file can be read and made again; the FILE is the fixed input, not this)."""
from __future__ import annotations

import json
import math

from . import RIDE

M_PER_DEG_LAT = 111_195.0
LAT0, LNG0 = 41.40, 2.10


def _prior() -> dict:
    """A saved ride due north at 6 m/s, a trackpoint every 5 s, 25 min: the segment is made on it."""
    pts, lat = [], LAT0
    for i in range(300):
        if i:
            lat += 6.0 * 5 / M_PER_DEG_LAT
        pts.append([i * 5000, round(lat, 7), LNG0, round(100 + i * 0.2, 1), 125 + i % 9])
    return {"t0": 1_799_990_000_000, "points": pts, "distance_km": 8.97, "avg_speed_kmh": 21.6}


def _ride() -> list:
    """The steps: start, claim, then a batch every 10 s (5 fixes and 5 readings); a fix and a heart rate every 2 s; a
    pause at 6:06 for 60 s (standing still), the GPS lost from 10:00 for 45 s (heart rate goes on), standing still
    without a pause from 12:40 for 30 s (fixes keep coming: auto-pause's case), a lap pressed at 5:00, and the speed
    swinging 5–8 m/s."""
    steps = [{"at": 0, "action": "start"}, {"at": 200, "action": "claim"}]
    lat, seq, batch, t = LAT0, 0, [], 0
    PAUSE, RESUME, LOST, BACK, END = 366_000, 426_000, 600_000, 645_000, 900_000   # pause and resume on the 2-s grid
    STILL, MOVE, LAP = 760_000, 790_000, 300_000
    while t <= END:
        v = 0.0 if PAUSE <= t < RESUME or STILL <= t < MOVE else 6.5 + 1.5 * math.sin(t / 47_000)
        if t:
            lat += v * 2 / M_PER_DEG_LAT
        if not (LOST <= t < BACK):
            seq += 1
            batch.append({"seq": seq, "kind": "location", "t": t, "lat": round(lat, 7), "lon": LNG0,
                          "accuracy_m": 6.0, "speed_mps": round(v, 2), "altitude_m": round(100 + 12 * math.sin(t / 120_000), 1)})
        seq += 1
        batch.append({"seq": seq, "kind": "heart_rate", "t": t, "bpm": int(128 + 22 * math.sin(t / 90_000) + (t // 2000) % 5)})
        t += 2000
        if t % 10_000 == 0 or t > END:
            steps.append({"at": t, "action": "samples", "samples": batch})
            batch = []
        if t == LAP:
            steps.append({"at": t, "action": "lap"})
        if t == PAUSE:
            steps.append({"at": t, "action": "pause"})
        if t == RESUME:
            steps.append({"at": t, "action": "resume"})
    steps.append({"at": END + 4000, "action": "stop"})
    return steps


def main() -> None:
    ride = {"note": "made-up ride, not a person's track", "prior": _prior(),
            "segment": {"name": "Replay climb", "from_km": 1.0, "to_km": 2.5}, "steps": _ride()}
    with open(RIDE, "w", encoding="utf-8") as f:
        json.dump(ride, f, separators=(",", ":"))


if __name__ == "__main__":
    main()
