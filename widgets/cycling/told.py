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
    time (its MOVING time, what «how long did I ride» answers), its clock (`duration_sec`: what a trim counts on) and
    whether it can be cut or put back; a segment's id, name, length, PR and count as he is compared now, in the list's order. The same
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
                      f"(to name a ride; totals are above, never the sum of these rows) (trim_ride: {SAY}):"] + [f"ride {s['id']} «{D._ride_label(s)}»: time {hms(s.get('moving_sec') if s.get('moving_sec') is not None else s.get('duration_sec'))}, clock (duration_sec) {s.get('duration_sec')}"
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
    """The question's last sentence: what follows the cut — and, for a ride whose pauses were never kept, the clock
    it had and the one it will have (with no pauses known, its clock runs from its start to its end, and can grow)."""
    from i18n import runtime as rt
    if got.get("had"):
        return rt.text("widgets.cycling.trim_after_made", "Its clock goes from {had} to {will}: its pauses were never "
                       "kept, so it runs from its start to its end. Its figures and segment times are worked out "
                       "again.").format(had=got["had"], will=got["will"])
    return rt.text("widgets.cycling.trim_after", "Its figures and segment times are worked out again, so a record can "
                   "appear or go.")


def spec_call(action: str, payload: dict) -> tuple[str, dict]:
    """Bind the end state to the recording, row or live segment resolved at the time of the order."""
    from . import actions as A, segment_actions as SA
    p = dict(payload or {})
    if action in ("save", "discard"):
        db = D._load()
        rid = (db.get("current") or {}).get("id")
        if action == "save":
            p["recording"] = rid
        else:
            p["remaining"] = sum(s["id"] != rid for s in db["sessions"]) if rid is not None else None
    if action not in ("show", "ghost_select"):
        return action, p
    db = D._load()
    if action == "show":
        view = p["view"] = A.view_of(db, p)
        part = str(p.get("part") or "").strip().lower() or PARTS.get(view, ("",))[0]
        p["part"] = None if view in PARTS["recording"] else part
        p["row_id"] = _row_id(db, p)
        p.pop("ghost", None)
    if action == "ghost_select" or (p["view"] == "ghost" and str(p.get("segment") or "").strip()):
        seg, _ = SA.inside_pick(db, p.get("segment"))
        p["segment" if action == "ghost_select" else "ghost"] = seg["id"] if seg else "not inside"
    return action, p


def _row_id(db: dict, p: dict) -> str:
    """Identify the rendered detail independently of its display label."""
    view = p["view"]
    if view not in ("ride", "segment"):
        return ""
    row = D.resolve_ride(db, p.get("ride") or "last") if view == "ride" else D.resolve_segment(db, p.get("segment"))
    return str(row["id"]) if row else "unresolved"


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


def name(address: str) -> str:
    """An address's name in his language: the bundle's `name_<address>`, the key the strip and the live pages read
    (§12.1) — one name per address, no table of them."""
    from i18n import runtime as rt
    return rt.text(f"widgets.cycling.name_{address}", address)


def _on_screen(db: dict) -> tuple[str, str]:
    """(view, part) the card shows: what its screen REPORTS, else the last address it was sent to."""
    try:
        from widgets import state_render
        f = ((state_render.read("cycling").get("surfaces") or [{}])[0]).get("fields") or {}
        if f.get("screen"):
            return f["screen"], f.get("part") or ""
    except Exception as e:  # noqa: BLE001 — no screen reports it: the address it was sent to
        log.info(f"cycling: on screen unread: {e!r}")
    ui = db.get("ui") or {}
    return ui.get("view") or "menu", ui.get("part") or ""


def sections() -> list[str]:
    """The addresses `show` opens by view with a name of their own: a screen the card reports (`data.views`) that the
    bundle names (`name_<address>`) — a row's page and the live ride are reached another way."""
    from i18n import runtime as rt
    return [v for v in D.views() if rt.text(f"widgets.cycling.name_{v}", "") and v not in PARTS["recording"]]


def _pages_line(db: dict, live: bool) -> str:
    """Every turn, every address by its name (the bundle's, never a copy): the sections (`show` view) and, during a
    ride, the page on screen and the three live pages (`show` view)."""
    out = "Its sections: " + ", ".join(f"«{name(k)}» (show view {k})" for k in sections()) + "."
    view, part = _on_screen(db)
    if view == "recording":                          # a card of an older build reports the mode and its part
        view = part if part in PARTS["recording"] else "data"
    here = name(view) if view in sections() or view in PARTS["recording"] else f"a {view}'s page"
    out += f" Page on screen: «{here}»" + (f", part {part}" if part and view in PARTS else "") + "."
    if not live:
        return out
    pages = ", ".join(f"«{name(k)}» (show view {k})" for k in PARTS["recording"])
    return f"{out} The live ride's pages: {pages}."


def _label(key: str) -> str:
    """A button's label as his screen shows it (the bundle's key the button reads), its symbols left out."""
    from i18n import runtime as rt
    return " ".join("".join(c for c in rt.text(f"widgets.cycling.{key}", key) if c.isalpha() or c.isspace()).split())


def _bar_line(v: dict) -> str:
    """The segment bar as its controls, each pill as it reads on his screen with its act — the first one carries the
    bar's own name for it (`seg_main`, its accessible label) — and the one the ghost races now."""
    gh = v.get("ghost") or {}
    if not gh.get("inside"):
        return ""
    many = len(gh["inside"]) > 1
    pills = ", ".join(f"«{(str(s['n']) + ' · ') if many else ''}{s['name']}»"
                      + (f", the «{_label('seg_main')}»" if s["n"] == 1 else "") + f" (ghost_select segment {s['id']})"
                      for s in gh["inside"])
    sel = next((s for s in gh["inside"] if s["id"] == gh.get("selected")), None)
    return (f" The segment bar: {pills}; the ghost races «{sel['name']}» now" if sel else f" The segment bar: {pills}") \
        + " (the Ghost page on one: show view ghost with its segment)."


def _controls_line(v: dict) -> str:
    """The live controls by the labels on his screen (the same bundle keys the buttons read) with their acts, as the
    pages are named; with the ride held, the choice that is open and its three answers (§12.4)."""
    if v.get("held"):
        ans = ", ".join(f"«{_label(k)}» ({a})" for k, a in (("save", "save"), ("discard", "discard"), ("continue", "resume")))
        return (f" The ride is HELD by stop, its clock stopped, and ONE choice is open on his screen: {ans}; nothing is "
                f"saved or discarded until he answers.")
    pause = ("resume", "resume") if v.get("paused") else ("pause", "pause")
    keys = (pause, ("lap", "lap"), ("hold_finish", "stop"))
    return (" The live controls: " + ", ".join(f"«{_label(k)}» ({a})" for k, a in keys)
            + "; stop holds the ride and asks save, discard or continue.")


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
            gh = v["ghost"]
            if gh["inside"]:                             # THE order, numbered as the bar shows it: 1 is the main one
                now_ms = time.time() * 1000
                segs = "; ".join(f"{s['n']} «{s['name']}» ({int((now_ms - s['entered_ms']) / 1000)} s in"
                                 + (f", PR {s['pr_time_sec']} s" if s.get("pr_time_sec") else "") + ")"
                                 for s in gh["inside"])
                bits.append(f"inside {len(gh['inside'])} segment(s): {segs}")
            elif gh["approach"]:
                bits.append(f"approaching segment «{v['ghost']['approach']['name']}»")
            controls = (" Save pending: waiting for the recording screen's final samples."
                        if v.get("save_request") else _controls_line(v))
            return ("Cycling on screen: " + ", ".join(bits) + _bikes_line(db) + "." + controls + _bar_line(v) + " "
                    + _pages_line(db, True))
        done = [s for s in sorted(db.get("sessions") or [], key=lambda s: str(s.get("started_at")), reverse=True)
                if s.get("status") == "done"]
        line = f"Cycling on screen: {len(done)} rides, {len(db.get('segments') or [])} segments"
        if done:
            s = done[0]
            from .ride_edit import hms         # its time: its moving time, as the page and the list show it
            line += (f"; last ride {str(s.get('started_at'))[:10]} {(s.get('distance_km') or 0):.1f} km in "
                     f"{hms(s.get('moving_sec') if s.get('moving_sec') is not None else s.get('duration_sec'))} moving" + (f" from {s['locality']}" if s.get("locality") else ""))
        return line + _bikes_line(db) + ". " + _pages_line(db, False)
    except Exception as e:  # noqa: BLE001 — a broken digest leaves the turn without the figures, never broken
        log.warning(f"cycling: prompt_digest failed: {e}")
        return ""


# Imported LAST, as `actions.py` does: data.py imports this module at its end, so either can be imported first.
from . import data as D  # noqa: E402
