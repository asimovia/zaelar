"""Cycling — what the widget tells the model: its read (`read_query`), the digest with the card open (`prompt_digest`)
and the blanks of its own questions (`confirm_values`). `data.py` re-exports them: the host looks them up there."""
from __future__ import annotations

import logging
import time

from . import bikes as BK
from . import names as NM
from . import recorder as R
from . import segment_page as SP
from . import stats as ST

log = logging.getLogger("widgets.cycling")
#: Each screen's own pages (`show`'s `part`), as its JS declares them (a test reads both); another view's is refused.
PARTS = {"recording": ("data", "map", "ghost"), "ride": ("figures", "charts", "splits", "segments"),
         "segments": ("list", "new"), "segment": ("ranking", "trend"), "stats": ("week", "month", "year", "all"),
         "setup": ("bikes", "heart", "zones", "options")}


def _options(db: dict) -> str:
    """His ride options as they stand, every key of `bikes.OPTIONS`: a new option is told with no line here."""
    return "his options (set_option): " + ", ".join(f"{k} {'on' if BK.pref(db)[k] else 'off'}" for k in BK.OPTIONS)


def _bikes_line(db: dict) -> str:
    b, bikes = BK.in_use(db), db.get("bikes") or []
    names = ", ".join(f"{x.get('name')} ({x.get('kind')})" for x in bikes)
    return (f"; bikes: {names}; riding: {b.get('name') if b else 'none chosen'}" if bikes else "; no bikes yet") + "; " + _options(db)


def read_query(question: str) -> str:
    """The Stats screen's totals first, then the saved rides and the segments as records (`widgets/read.py`'s seam): the
    totals answer «how much», the rows only name a thing (`stats.said`), so no total is a sum of rows; a ride's id, its
    riding time (`duration_sec`: what a trim counts on, the length every figure of it is said in) and whether it can be
    cut or put back; a segment's id, name, length, PR and count as he is compared now, in the list's order. The same
    rows whatever is asked: the row is chosen by the model, never by matching words here."""
    try:
        db = D._load()
        saved = [s for s in sorted(db.get("sessions") or [], key=lambda s: str(s.get("started_at")), reverse=True)
                 if s.get("status") == "done"]
        every = SP.ordered(db)
        done, segs = saved[:D.RIDES_IN_VIEW], every[:D.SEGMENTS_IN_READ]
    except Exception as e:  # noqa: BLE001 — a broken read answers nothing, said
        log.warning(f"cycling: read_query failed: {e}")
        return ""
    from .ride_edit import SAY, hms
    from .ride_page import restorable
    def head(what, shown, total, by):      # a cut list says it is cut, and how the rest is reached
        return f"{what} — {shown} of {total} shown" + (f"; any other is named by its {by}" if shown < total else "")
    return "\n".join([ST.said(db), _options(db) + ".", f"{head('Saved rides, newest first', len(done), len(saved), 'name, town or date')} "
                      f"(to name a ride; totals are above, never the sum of these rows) (trim_ride: {SAY}):"] + [f"ride {s['id']} «{D._ride_label(s)}»: duration_sec {s.get('duration_sec')}"
                     + ("" if s.get("timeline") else ", its pauses were not kept (a trim takes its clock)")
                     + (", trimmed (restore_ride puts it back)" if restorable(s) else "") for s in done]
                     + [head("Segments, most ridden first", len(segs), len(every), "name") + ":"]
                     + [f"segment {g['id']} «{g.get('name') or ''}»: {(g.get('distance_m') or 0) / 1000:.2f} km, PR "
                        f"{hms(g['pr_time_sec']) if g.get('pr_time_sec') else 'none'}, {g['attempts']} attempts" for g in segs])


def confirm_values(action: str, payload: dict) -> dict:
    """The blanks of this widget's own questions (`confirm_gate.facts`): what a trim keeps and the ride's length."""
    if action != "trim_ride":
        return {}
    from . import ride_edit as RE
    p = payload or {}
    try:
        s = D.resolve_ride(D._load(), p.get("ride"))
        if s and p.get("still") in (True, "true", 1):
            got = RE.said(s, None, None, still=True)
        else:
            got = RE.said(s, *(None if p.get(k) in (None, "") else float(p[k]) for k in ("from_s", "to_s"))) if s else {}
        return {**got, "after": _after(got)} if got else {}
    except (TypeError, ValueError, NM.Ambiguous) as e:   # not seconds, or not one ride: the act refuses it itself
        log.info(f"cycling: confirm_values: {e}")
        return {}


def _after(got: dict) -> str:
    """The question's last sentence: what follows the cut — and, for a ride whose pauses were never kept, the riding
    time it had and the one it will have (its riding time becomes its clock, and can grow)."""
    from i18n import runtime as rt
    if got.get("had"):
        return rt.text("widgets.cycling.trim_after_made", "Its riding time goes from {had} to {will}: its pauses were "
                       "never kept, so its clock becomes its riding time. Its figures and segment times are worked out "
                       "again.").format(had=got["had"], will=got["will"])
    return rt.text("widgets.cycling.trim_after", "Its figures and segment times are worked out again, so a record can "
                   "appear or go.")


def would_refuse(action: str, payload: dict) -> dict | None:
    """The refusal a trim WOULD get, read before anyone is asked (`contract.would_refuse`): both ways of giving the
    stretch at once, or a still cut with nothing to cut, is said dry — never after a question."""
    p = payload or {}
    if action != "trim_ride" or p.get("still") not in (True, "true", 1):
        return None
    if any(p.get(k) not in (None, "") for k in ("from_s", "to_s")):
        return {"ok": False, "error": "still_or_stretch"}
    from . import ride_edit as RE
    try:
        s = D.resolve_ride(D._load(), p.get("ride"))
        return RE.dry(s, True) if s else None
    except NM.Ambiguous as e:                            # not one ride: the act's own door asks which
        log.info(f"cycling: would_refuse: {e}")
        return None


def prompt_digest() -> str:
    """With the card open: the ride in progress (or the last one), so «how fast am I going?» needs no round trip."""
    try:
        db = D._load()
        cur = db.get("current")
        if db.get("status") == "running" and cur:
            v = D._live(db, cur, time.time() * 1000)
            bits = [f"ride running for {v['elapsed_s'] // 60} min" + (" (auto-paused: standing still)" if v["auto_paused"]
                                                                   else " (paused)" if v["paused"] else "")
                    + (f", lap {v['lap']['n']}" if v["lap"] else ""),
                    f"{v['distance_km']:.2f} km", (f"{v['speed_kmh']} km/h now" if (v["fix_age_s"] or 0) <= R.FIX_STALE_S
                                                   else "standing still (0 km/h)" if v["still"]
                                                   else f"speed not available (no GPS fix for {v['fix_age_s']} s)")]
            if v["avg_speed_kmh"] is not None:
                bits.append(f"avg {v['avg_speed_kmh']} km/h")
            if v["heart_rate"] is not None:
                bits.append(f"heart rate {v['heart_rate']} bpm (zone {v['zone']['min']}-{v['zone']['max']}: "
                            f"{v['zone_status']})")
            elif v["strap"] or v["has_heart_rate"]:
                name = (v["strap"] or {}).get("name") or "the strap"
                bits.append(f"heart rate: looking for {name} (chosen on the recording phone, no reading arriving)")
            else:
                bits.append("no heart-rate strap chosen")
            a = v["ghost"]["active"]
            if a:
                el = (time.time() * 1000 - a["entered_ms"]) / 1000
                pr = f", PR {a['pr_time_sec']} s" if a.get("pr_time_sec") else ""
                bits.append(f"inside segment «{a['name']}» for {int(el)} s{pr}")
            elif v["ghost"]["approach"]:
                bits.append(f"approaching segment «{v['ghost']['approach']['name']}»")
            return "Cycling on screen: " + ", ".join(bits) + _bikes_line(db) + "."
        done = [s for s in sorted(db.get("sessions") or [], key=lambda s: str(s.get("started_at")), reverse=True)
                if s.get("status") == "done"]
        line = f"Cycling on screen: {len(done)} rides, {len(db.get('segments') or [])} segments"
        if done:
            s = done[0]
            from .ride_edit import hms         # its riding time to the second, as the page and a trim count it
            line += (f"; last ride {str(s.get('started_at'))[:10]} {(s.get('distance_km') or 0):.1f} km in "
                     f"{hms(s.get('duration_sec'))} of riding" + (f" from {s['locality']}" if s.get("locality") else ""))
        return line + _bikes_line(db) + "."
    except Exception as e:  # noqa: BLE001 — a broken digest leaves the turn without the figures, never broken
        log.warning(f"cycling: prompt_digest failed: {e}")
        return ""


# Imported LAST, as `actions.py` does: data.py imports this module at its end, so either can be imported first.
from . import data as D  # noqa: E402
