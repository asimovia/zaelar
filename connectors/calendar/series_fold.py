"""connectors/calendar/series_fold.py — a repeating event born in Google is ONE appointment here (V2-980-T1).

THE MEASUREMENT (2026-12-23). One daily all-day event of sixteen days is ONE master in Google. The sync reads
instances (`singleEvents`, so the sync token and the instance ids stay Google's own) and kept each as a loose row:
the question listed sixteen appointments, the delete made sixteen calls, the reader showed sixteen.

THE SHAPE. The instances of one (`googleCalendarId`, `googleSeriesId`) fold into ONE row keyed by the master id:

    "googleId": <master>, "googleSeriesId": <master>,
    "date": <first day>, "endDate": <last day>      (only a STRETCH: whole days, one after another, none missing)
    "googleDays": [{"date", "googleId", "googleUpdated"}, …]   (its days, each with ITS instance id, in order)

A day deleted in Google leaves the list. A day MOVED or CHANGED there (another start than the rule's, another title)
is its own row, `googleSeriesId` kept, never inside the fold. Rows stored loose before fold on the first pass, the
earliest one's `meetingId` and the notice of the nearest day kept: a series stores ONE notice, the next one, like the
agenda's own series (`widgets/agenda/reminders.roll_series`), and the clock store keeps only what a row carries.

Pure: rows in, rows out. `merge` unfolds what is stored, applies Google's delta per instance, and folds again."""
from __future__ import annotations

import datetime as _dt
import time


def _day_of(inst: dict) -> dict:
    """What a day of the fold keeps of its instance; everything else is the series' own."""
    return {k: inst[k] for k in ("date", "googleId", "googleUpdated") if k in inst}


def _notice_of(row: dict) -> dict:
    """The notice of the fold: the nearest day's, carried by the row (the clock store reads it there)."""
    return {k: row[k] for k in ("reminder_id", "remindAt", "remindAsked", "remindFor") if k in row}


def _without(row: dict, *keys: str) -> dict:
    """`row` less its notice and `keys` (an instance's own bookkeeping, never the fold's)."""
    drop = {*keys, *_notice_of({k: 1 for k in row})}
    return {k: v for k, v in row.items() if k not in drop}


def unfold(row: dict) -> list[dict]:
    """The instances a stored row stands for: itself, or one per day of a fold."""
    days = row.get("googleDays")
    if not isinstance(days, list) or not days:
        return [row]
    base = _without(row, "googleDays", "endDate", "googleUpdated")
    out, held = [], str(row.get("remindFor") or str(row.get("remindAt") or "")[:10] or row.get("date") or "")
    for d in days:
        inst = {**base, **_day_of(d), "googleOriginal": _rule_slot(row, d)}
        if d.get("date") == held:                  # the one notice goes back to the day it rings for
            inst.update(_notice_of(row))
        out.append(inst)
    return out


def _rule_slot(row: dict, day: dict) -> str:
    return f"{day.get('date')} {'' if row.get('allDay') else row.get('startTime') or ''}".strip()


def _detached(m: dict, title: str) -> bool:
    """A day the series' owner moved or renamed in Google: its own appointment, tied to the series by id."""
    slot = f"{m.get('date')} {'' if m.get('allDay') else m.get('startTime') or ''}".strip()
    return bool(m.get("googleOriginal")) and m["googleOriginal"] != slot or str(m.get("title") or "") != title \
        or bool(m.get("endDate") or m.get("lastDay"))


def _title(group: list[dict]) -> str:
    seen: dict[str, int] = {}
    for m in group:
        seen[str(m.get("title") or "")] = seen.get(str(m.get("title") or ""), 0) + 1
    return max(seen, key=lambda t: (seen[t], -min(i for i, m in enumerate(group) if str(m.get("title") or "") == t)))


def stretch_end(days: list[str], all_day: bool) -> str:
    """The last day when `days` are whole days one after another, none missing; "" for a true series."""
    if not all_day or len(days) < 2:
        return ""
    d = [_dt.date.fromisoformat(x) for x in days]
    return days[-1] if all((b - a).days == 1 for a, b in zip(d, d[1:])) else ""


def fold(rows: list[dict], new_keys: list) -> tuple[list[dict], list]:
    """`rows` with every series' instances folded into one row; `new_keys` re-addressed to the row they now live in
    (a new day of a known series is a change of that row, a new series is one new row)."""
    groups: dict[tuple, list[dict]] = {}
    out: list[dict] = []
    for m in rows:
        sid = m.get("googleSeriesId") if m.get("source") == "google" else ""
        if sid:
            groups.setdefault((m.get("googleCalendarId"), sid), []).append(m)
        else:
            out.append(m)
    # The MASTER itself, as a row: what creating the series here (the undo of its deletion) stored before Google read
    # its instances back. It is the same appointment: its id and notice go to the fold, never a second row.
    hosts = {(m.get("googleCalendarId"), m.get("googleId")): m for m in out
             if m.get("source") == "google" and (m.get("googleCalendarId"), m.get("googleId")) in groups}
    out = [m for m in out if not any(m is h for h in hosts.values())]
    moved_to: dict[tuple, tuple] = {}
    for (cal, sid), group in groups.items():
        title = _title(group)
        inside = sorted((m for m in group if not _detached(m, title)), key=lambda m: str(m.get("date") or ""))
        for m in group:
            if m not in inside:
                m.pop("googleOriginal", None)
                if (host := next((x for x in group if x.get("meetingId") and x not in (m,) and x in inside), None)):
                    m.setdefault("fromSeriesId", host["meetingId"])
                out.append(m)
        if not inside:
            continue
        out.append(_one(([hosts[cal, sid]] if (cal, sid) in hosts else []) + inside, sid, bool(hosts.get((cal, sid)))))
        for m in inside:
            moved_to[cal, m["googleId"]] = (cal, sid)
    return out, list(dict.fromkeys(moved_to.get(k, k) for k in new_keys))


def _one(inside: list[dict], sid: str, hosted: bool = False) -> dict:
    host, inside = (inside[0], inside[1:]) if hosted else (None, inside)
    first = inside[0]
    row = _without(first, "googleOriginal", "endDate", "lastDay")
    row["googleId"] = row["googleSeriesId"] = sid
    row["meetingId"] = next((m["meetingId"] for m in ([host] if host else []) + inside if m.get("meetingId")), None)
    if row["meetingId"] is None:
        row.pop("meetingId")
    row["googleDays"] = [_day_of(m) for m in inside]
    row["googleUpdated"] = max(str(m.get("googleUpdated") or "") for m in inside)
    if (end := stretch_end([str(m["date"]) for m in inside], bool(first.get("allDay")))):
        row["endDate"] = end
    today = time.strftime("%Y-%m-%d")
    noticed = [m for m in ([host] if host else []) + inside if m.get("reminder_id")]
    if (keep := next((m for m in noticed if str(m.get("date") or "") >= today), noticed[-1] if noticed else None)):
        row.update(_notice_of(keep))
        row["remindFor"] = str(keep.get("date") or "")
    return row


def cut_rule(recurrence: list, first_gone: str, all_day: bool) -> tuple[list, str]:
    """The master's rule ending the day BEFORE `first_gone` (YYYY-MM-DD): every RRULE loses its COUNT and its UNTIL and
    takes the new end; EXDATEs stay. `(rule, "")`, or `([], why)` when a cut would leave it half done — an RDATE
    on or after that day is a day the rule does not own, and it would stay (said, never left behind in silence)."""
    end = (_dt.date.fromisoformat(first_gone) - _dt.timedelta(days=1)).strftime("%Y%m%d")
    out = []
    for line in recurrence or []:
        head, _, val = str(line).partition(":")
        if head.upper().startswith("RDATE") and any(x[:8] >= first_gone.replace("-", "") for x in val.split(",") if x):
            return [], "rdate_after_cut"
        if head.upper() == "RRULE":
            parts = [p for p in val.split(";") if p and p.split("=")[0].upper() not in ("COUNT", "UNTIL")]
            line = "RRULE:" + ";".join(parts + [f"UNTIL={end}" if all_day else f"UNTIL={end}T235959Z"])
        out.append(line)
    return (out, "") if any(str(x).upper().startswith("RRULE") for x in out) else ([], "no_rule")
