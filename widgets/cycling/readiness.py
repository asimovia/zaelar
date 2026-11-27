"""«Ready to ride?» — three lights before a ride: legs, food, weather (V2-901, ported from the source app).

The WEATHER light is deterministic: the forecast over the window the ride is expected to last (the mean of his
last five rides, two hours with no history), judged by fixed thresholds. The LEGS light was handed to a language
model in the source, but with its rule written out in the prompt (a ride under 12 h ago of over 30 min or 15 km is
loaded legs; rides back to back or a hard one under 24 h ago is red; nothing in 48 h is recovered) — that rule runs
here as written, from his own rides, with no model. The FOOD light needs the meals of the last 12 h, which live in
another widget (a diet widget to come) and reach this one only through the core; it sits behind ONE function,
`evaluate_with_model`, which answers «not available» until then. Its instructions are kept as DATA in
`readiness_prompt.json`, generalised (no language baked in), ready for that seam.

Labels are not built here: each light carries a `code` and its `params`, and the card says them in the person's
language.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from . import engine as E
from . import net

_log = logging.getLogger(__name__)

TTL_S = 30 * 60
PROMPT_FILE = Path(__file__).with_name("readiness_prompt.json")


def judge_weather(w: dict | None, hours: float) -> dict:
    """The source's heuristic, weighted to sustained heat over the ride: red for rain now, rain ≥70 %, heat ≥30°
    or ≥27° with UV ≥7; yellow for rain 40–70 %, heat ≥26° or cold ≤4°; green otherwise."""
    if not w or not isinstance(w.get("t_now"), (int, float)):
        return {"level": "gray", "code": "no_data", "params": {}}
    horizon = w["horizon"]
    n = max(2, min(horizon, int(-(-hours // 1))))
    temps = [x for x in (w.get("temps") or [])[:n] if isinstance(x, (int, float))]
    probs = [x for x in (w.get("probs") or [])[:n] if isinstance(x, (int, float))]
    uvs = [x for x in (w.get("uv") or [])[:n] if isinstance(x, (int, float))]
    t_now = w["t_now"]
    t_max = max(temps) if temps else t_now
    prob = max(probs) if probs else 0
    uv = max(uvs) if uvs else 0
    dur = E.jround(hours, 1)
    if (w.get("precip_now") or 0) > 0.2:
        lv, code, params = "red", "rain_now", {}
    elif prob >= 70:
        lv, code, params = "red", "rain_likely", {"pct": prob, "hours": dur}
    elif t_max >= 30:
        lv, code, params = "red", "heat", {"temp": E.jround(t_max), "hours": n}
    elif t_max >= 27 and uv >= 7:
        lv, code, params = "red", "heat_uv", {"uv": E.jround(uv)}
    elif prob >= 40:
        lv, code, params = "yellow", "rain_possible", {"pct": prob}
    elif t_max >= 26:
        lv, code, params = "yellow", "warming", {"now": E.jround(t_now), "max": E.jround(t_max), "hours": n}
    elif t_now <= 4:
        lv, code, params = "yellow", "cold", {"temp": E.jround(t_now)}
    else:
        lv, code, params = "green", "stable", {"temp": E.jround(t_now), "hours": dur}
    return {"level": lv, "code": code, "params": params, "temp_now": t_now, "temp_max": t_max,
            "precip_prob_max": prob, "uv_max": uv, "hours_evaluated": n}


#: The source's legs rule (its prompt's «CRITERIOS»), with the two words it left to the model made explicit: a HARD ride
#: is two hours or 50 km; rides BACK TO BACK are two of over 15 minutes inside 24 hours.
LOADED_H, LOADED_MIN, LOADED_KM = 12, 30, 15
HEAVY_H, HARD_MIN, HARD_KM, BACK_TO_BACK_MIN = 24, 120, 50, 15


def _ended_ms(s: dict) -> float:
    if s.get("ended_at"):
        return E.ts_ms(s["ended_at"])
    return E.ts_ms(s.get("started_at")) + float(s.get("duration_sec") or 0) * 1000


def judge_legs(db: dict, now_ms: float) -> dict:
    """The legs light from his own rides, by the source's rule (no model)."""
    done = [s for s in db.get("sessions") or [] if s.get("status") == "done"]
    ago = [((now_ms - _ended_ms(s)) / 3600000, (s.get("duration_sec") or 0) / 60, s.get("distance_km") or 0)
           for s in done]
    ago = [a for a in ago if a[0] >= 0]
    day = [a for a in ago if a[0] < HEAVY_H]
    if sum(1 for a in day if a[1] > BACK_TO_BACK_MIN) >= 2:
        return {"level": "red", "code": "back_to_back", "params": {"n": len(day)}}
    hard = [a for a in day if a[1] >= HARD_MIN or a[2] >= HARD_KM]
    if hard:
        return {"level": "red", "code": "hard_ride", "params": {"hours": E.jround(min(a[0] for a in hard))}}
    loaded = [a for a in ago if a[0] < LOADED_H and (a[1] > LOADED_MIN or a[2] > LOADED_KM)]
    if loaded:
        return {"level": "yellow", "code": "legs_loaded", "params": {"hours": E.jround(min(a[0] for a in loaded))}}
    return {"level": "green", "code": "recovered", "params": {}}


def recent_rides(db: dict, now_ms: float) -> list:
    """The rides of the last seven days, as the model was given them in the source."""
    out = []
    for s in sorted(db.get("sessions") or [], key=lambda s: str(s.get("started_at")), reverse=True):
        if s.get("status") != "done" or now_ms - E.ts_ms(s.get("started_at")) > 7 * 86400000:
            continue
        out.append({"hours_ago": E.jround((now_ms - E.ts_ms(s["started_at"])) / 3600000),
                    "km": E.jround(s.get("distance_km") or 0, 1), "min": E.jround((s.get("duration_sec") or 0) / 60),
                    "avg_hr": s.get("avg_hr"), "avg_kmh": s.get("avg_speed_kmh")})
        if len(out) >= 10:
            break
    return out


def avg_duration_hours(db: dict) -> float:
    last = [s.get("duration_sec") or 0 for s in sorted(db.get("sessions") or [], key=lambda s: str(s.get("started_at")),
                                                          reverse=True)
            if s.get("status") == "done" and (s.get("duration_sec") or 0) > 600][:5]
    return (sum(last) / len(last)) / 3600 if last else 2.0


def prompt() -> dict:
    """The model's instructions for the legs and food lights, as data."""
    try:
        return json.loads(PROMPT_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        _log.debug("cycling.readiness: %s", e)   # said, never silent
        return {}


def evaluate_with_model(rides: list, meals: list) -> dict | None:
    """The food light (and, when it exists, a model's view of the legs) from a language model. NOT AVAILABLE until the
    core's model seam exists (V2-902): the widget may not call a model itself, and meals live in another widget.
    Returns None: the legs light then follows the source's rule (`judge_legs`), the food light says «not yet»."""
    return None


def compute(db: dict, lat=None, lng=None, now_ms: float | None = None, weather=net.weather_window) -> dict:
    now_ms = now_ms if now_ms is not None else time.time() * 1000
    if not (isinstance(lat, (int, float)) and isinstance(lng, (int, float))):
        lat = lng = None
        last = sorted((s for s in db.get("sessions") or [] if s.get("start_lat") is not None),
                      key=lambda s: str(s.get("started_at")), reverse=True)
        if last:                                          # the source's fallback: where the last ride started
            lat, lng = last[0]["start_lat"], last[0]["start_lng"]
    hours = avg_duration_hours(db)
    w = weather(lat, lng, hours) if lat is not None else None
    llm = evaluate_with_model(recent_rides(db, now_ms), [])
    unavailable = {"level": "gray", "code": "model_unavailable", "params": {}}
    return {
        "computed_at": E.iso(now_ms),
        "muscle": (llm or {}).get("muscle") or judge_legs(db, now_ms),
        "nutrition": (llm or {}).get("nutrition") or unavailable,
        "weather": judge_weather(w, hours) if lat is not None else {"level": "gray", "code": "no_place", "params": {}},
        "avg_duration_hours": E.jround(hours, 1),
    }


def fresh(cached: dict | None, now_ms: float | None = None) -> bool:
    if not cached or not cached.get("computed_at"):
        return False
    now_ms = now_ms if now_ms is not None else time.time() * 1000
    return now_ms - E.ts_ms(cached["computed_at"]) < TTL_S * 1000
