"""widgets/agenda/reach.py — WHICH DAYS of one appointment an order touches, and HOW Google takes it (V2-980-T1).

One answer per row, whatever its shape, read by every order that changes days — cancel (one row or several), clear a
window, move, edit:
  · `single` — one appointment; a STRETCH (whole days one after another, `endDate`) is one too: one event in Google;
  · `series` — the agenda's own rule (`repeat`): its master in Google is ours, a day is a skip on it;
  · `fold`   — a series born in Google, folded into one row (`googleDays`): each day is an instance there, and the
               master answers for all of them (`gseries` does it).
`scope` says what of a row the order means. A true series (days apart) named with no day, no `whole` and no `from` is
a QUESTION, never the whole series (V2-769 measured the model losing the day), and when several rows are named one
such row stops the whole call: nothing is changed until he says which days."""
from __future__ import annotations

SINGLE, SERIES, FOLD = "single", "series", "fold"
WHOLE, DAY, FROM, ASK = "whole", "day", "from", "ask"


def kind(m: dict) -> str:
    if isinstance(m.get("repeat"), dict):
        return SERIES
    if isinstance(m.get("googleDays"), list) and m["googleDays"]:
        return FOLD
    return SINGLE


def by_rule(m: dict) -> bool:
    """A row whose days a rule gives (ours or Google's): it is one appointment however many days it shows."""
    return kind(m) != SINGLE


def from_of(payload: dict) -> str:
    from .edit import _FROM_KEYS
    return next((str(payload[k]) for k in _FROM_KEYS if str(payload.get(k) or "").strip()), "")


def _flag(payload: dict, key: str) -> bool:
    v = (payload or {}).get(key)
    return v is True or str(v or "").strip().lower() in ("true", "1", "yes", "y", "si", "sí")


def scope(m: dict, payload: dict, day: str) -> tuple[str, str]:
    """What of `m` the order means: (WHOLE, ""), (DAY, the day), (FROM, what he said) or (ASK, the sentence)."""
    from . import recur
    if kind(m) == SINGLE:
        return WHOLE, ""
    whole = _flag(payload, "whole") or _flag(payload, "all")
    if (raw := from_of(payload)):
        return FROM, raw
    if day and not whole:
        return DAY, day
    if whole or recur.stretch(m):
        return WHOLE, ""
    return ASK, ask(m)


def ask(m: dict) -> str:
    """The question for a true series named with no day: what each scope is called, and that nothing changed."""
    from . import recur
    if kind(m) == FOLD:
        days = [str(d.get("date") or "") for d in m["googleDays"]]
        how = f"{len(days)} días, del {days[0]} al {days[-1]}"
    else:
        how = recur.describe(m["repeat"])
    return (f"«{m.get('title')}» se repite ({how}): para quitar UN día vuelve a llamar con `date` (ese día, p.ej. «el "
            f"martes que viene»); para borrar la serie entera, con `whole: true`; para dejarla de tener desde un día, "
            f"con `from`. No he borrado nada.")


def needs_scope(rows: list[dict], payload: dict, day: str) -> dict | None:
    """The refusal when ANY named row is a true series with no scope; None when every row knows its days."""
    for m in rows:
        what, why = scope(m, payload, day)
        if what == ASK:
            return {"ok": False, "code": "series_needs_scope", "error": why, "detail": why}
    return None


def row_of(db: dict, occ: dict) -> dict | None:
    """The STORED row a drawn occurrence came from (a series' day, a stretch's day, a fold's day); None when the
    occurrence is the stored row itself."""
    if not occ.get("seriesDate"):
        return None
    mid = str(occ.get("meetingId") or "")
    for m in db.get("meetings", []):
        if mid and str(m.get("meetingId") or "") == mid:
            return m
    return next((m for m in db.get("meetings", []) if by_rule(m) or m.get("endDate")
                 if m.get("date") == occ["seriesDate"] and m.get("title") == occ.get("title")
                 and m.get("startTime") == occ.get("startTime")), None)


def one_day(m: dict, day: str) -> dict:
    """ONE day of a fold as the single appointment Google holds for it (its instance id), for an order about that day
    alone (an invitation); the row itself when `m` is no fold or `day` is none of its days."""
    if kind(m) != FOLD:
        return m
    d = next((x for x in m["googleDays"] if str(x.get("date") or "") == day), None)
    if d is None:
        return m
    return {**{k: v for k, v in m.items() if k not in ("googleDays", "endDate")}, "date": day, "googleId": d["googleId"]}


def days_ahead(m: dict) -> list[dict]:
    """Each day of a fold as `one_day`, for a reader looking for the NEXT appointment; the row itself otherwise."""
    return [one_day(m, str(d.get("date") or "")) for d in m["googleDays"]] if kind(m) == FOLD else [m]
