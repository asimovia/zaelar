"""Cycling — a ride's figures from its track: the stats of a saved ride (distance, moving time and its average,
elevation, heart rate, top speed) and its splits by distance. Pure; the shared arithmetic (`counted`, `moving`, the
geometry) is `engine.py`'s, so the stats and the recorder count one ride by one rule."""
from __future__ import annotations

from .engine import _geo, _num, avg_kmh, counted, haversine_km, jround, moving, smooth_median, ts_ms


def compute_session_stats(trackpoints: list) -> dict | None:
    """Stats from the trackpoints: the distance by the one rule of what a ride counts (`engine.counted`, the rule the
    recorder adds and `moving` reads), moving time and its km (`moving`), elevation ± on a smoothed altitude and the
    heart rate over steps of up to 10 min, the top speed capped at 100 km/h."""
    tps = _geo(trackpoints or [])
    if len(tps) < 2:
        return None
    dist_m = elev_gain = elev_loss = max_speed = 0.0
    moving_sec, moving_km = moving(tps)
    hr_sum = hr_count = hr_max = 0
    alt = smooth_median([p.get("altitude_m") for p in tps], 5)
    for i in range(1, len(tps)):
        a, b = tps[i - 1], tps[i]
        d_km = haversine_km(a["lat"], a["lng"], b["lat"], b["lng"])
        d_sec = (ts_ms(b["ts"]) - ts_ms(a["ts"])) / 1000
        if counted(d_km, d_sec):
            dist_m += d_km * 1000
        if d_sec <= 0 or d_sec > 600:
            continue
        v = (d_km / d_sec) * 3600
        if max_speed < v < 100:
            max_speed = v
        if alt[i] is not None and alt[i - 1] is not None:
            da = alt[i] - alt[i - 1]
            if da > 0:
                elev_gain += da
            else:
                elev_loss += -da
        hr = b.get("heart_rate")
        if _num(hr) and hr > 0:
            hr_sum += hr
            hr_count += 1
            hr_max = max(hr_max, hr)
    total = jround((ts_ms(tps[-1]["ts"]) - ts_ms(tps[0]["ts"])) / 1000)
    dist_km = dist_m / 1000
    avg = avg_kmh(moving_km, moving_sec, 2) or 0
    return {
        "duration_sec": total,
        "moving_time_sec": jround(moving_sec),
        "distance_km": jround(dist_km, 2),
        "avg_speed_kmh": jround(avg, 2),
        "max_speed_kmh": jround(max_speed, 2),
        "elevation_gain_m": jround(elev_gain),
        "elevation_loss_m": jround(elev_loss),
        "avg_hr": jround(hr_sum / hr_count) if hr_count else None,
        "max_hr": hr_max or None,
        "trackpoint_count": len(tps),
    }


def compute_session_splits(trackpoints: list, km_per_split: float = 1) -> list:
    """Splits by distance (1 km by default): time, speed, climb and mean heart rate of each."""
    tps = _geo(trackpoints or [])
    if len(tps) < 2:
        return []
    splits: list = []
    acc_km, start_idx, split_elev = 0.0, 0, 0.0
    last_alt = tps[0].get("altitude_m")
    for i in range(1, len(tps)):
        a, b = tps[i - 1], tps[i]
        acc_km += haversine_km(a["lat"], a["lng"], b["lat"], b["lng"])
        b_alt = b.get("altitude_m")
        if b_alt is not None and last_alt is not None:
            d = b_alt - last_alt
            if d > 0:
                split_elev += d
            last_alt = b_alt
        elif b_alt is not None:
            last_alt = b_alt
        if acc_km >= km_per_split:
            sl = tps[start_idx:i + 1]
            sec = jround((ts_ms(sl[-1]["ts"]) - ts_ms(sl[0]["ts"])) / 1000)
            hrs = [p["heart_rate"] for p in sl if _num(p.get("heart_rate")) and p["heart_rate"] > 0]
            splits.append({
                "idx": len(splits) + 1,
                "distance_km": jround(acc_km, 2),
                "duration_sec": sec,
                "avg_speed_kmh": jround(acc_km / (sec / 3600), 2) if sec > 0 else 0,
                "elevation_gain_m": jround(split_elev),
                "avg_hr": jround(sum(hrs) / len(hrs)) if hrs else None,
            })
            acc_km, start_idx, split_elev = 0.0, i, 0.0
    return splits
