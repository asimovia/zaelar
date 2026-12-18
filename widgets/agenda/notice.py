"""widgets/agenda/notice.py — the CONSEQUENCE bounds of a standalone notice (refactor2710-06 T-06).

The model fills the notice's slots when it asks for one; this module never reads his words. The slots:

  · `notice_at` — the absolute instant it rings, `YYYY-MM-DD HH:MM` or ISO 8601;
  · `before`    — or an ISO 8601 offset from the thing it announces (`-PT30M`, `-P1D`), which needs `commitment_at`;
  · `commitment_at` — when the thing itself happens (optional);
  · `commitment` — what it is, in his words: what the notice says. A notice with nothing to say is `asked` (H6).

What it bounds, and only that:
  · a notice that would ring AFTER the thing it announces is not scheduled there (V2-167: «remind me on Wednesday»
    asked on a Wednesday landed six days after the Thursday deadline) — it is `asked`, never moved by a guess;
  · an instant already gone TODAY rings soon (`SOON_S`); a day already gone schedules nothing (`cannot`);
  · it is a `say` row (INI-090 S1 F4) that tells him what he asked to be told, as a notice — never an order to the
    agent (V2-214: «I have to renew…» fired as «file this»), never his words wrapped in our instruction.
No slot to place it → `asked`. Pure; `now` is injectable, else the agenda's one clock (`past._clock`), never the wall's."""
from __future__ import annotations

import datetime as _dt
from loguru import logger

from . import past

#: How soon a notice rings when the instant he gave already passed today.
SOON_S = 300
_UNITS = {"D": 86400, "H": 3600, "M": 60, "S": 1}


def _instant(value) -> _dt.datetime | None:
    try:
        return _dt.datetime.fromisoformat(str(value or "").strip()).replace(tzinfo=None, second=0, microsecond=0)
    except ValueError:
        logger.debug(f"agenda.notice: {value!r} is not an instant")
        return None


def offset_s(value) -> int | None:
    """An ISO 8601 duration with an optional sign (`-PT30M`, `-P1DT2H`, `PT45S`) in seconds, or None."""
    s = str(value or "").strip().upper()
    sign = -1 if s.startswith("-") else 1
    s = s.lstrip("+-")
    if not s.startswith("P") or len(s) < 3:
        return None
    total, num, in_time = 0, "", False
    for ch in s[1:]:
        if ch == "T":
            in_time = True
        elif ch.isdigit():
            num += ch
        elif ch in _UNITS and num and (in_time or ch == "D"):
            total, num = total + int(num) * _UNITS[ch], ""
        else:
            return None
    return None if num else sign * total


def bound(payload: dict, now: _dt.datetime | None = None) -> dict:
    """`{"verdict", "at", "why"}` — `met` with the instant to schedule (`YYYY-MM-DD HH:MM`), `asked` when a slot it
    needs is missing or would ring after the thing, `cannot` when the day is already gone."""
    p = payload if isinstance(payload, dict) else {}
    now = now or past._clock()
    thing = _instant(p.get("commitment_at"))
    at = _instant(p.get("notice_at"))
    if at is None and p.get("before"):
        off = offset_s(p.get("before"))
        if thing is None or off is None:
            return {"verdict": "asked", "at": "", "why": "an offset needs the moment of the thing it precedes"}
        at = thing + _dt.timedelta(seconds=off)
    if at is None:
        return {"verdict": "asked", "at": "", "why": "no moment to ring at"}
    if thing is not None and at > thing:                # AT the moment of the thing is a notice, after is not
        return {"verdict": "asked", "at": "", "why": "it would ring after the thing it announces"}
    if at <= now:
        if at.date() != now.date():
            return {"verdict": "cannot", "at": "", "why": "that day is already gone"}
        at = now + _dt.timedelta(seconds=SOON_S)
        if thing is not None and at > thing:
            return {"verdict": "cannot", "at": "", "why": "the thing is about to happen"}
    return {"verdict": "met", "at": at.strftime("%Y-%m-%d %H:%M"), "why": ""}


def schedule(write, data: dict) -> tuple[dict, str]:
    """Put the model's notice on a timed row through `write(say, when, title)`: `(result, verdict)`. A ONE-OFF instant
    (the slots, or a `schedule` that is an ISO instant) is bounded here; a cadence («every 30m», a cron line, or a
    `repeat`) is the model's own and goes as it is. The row SAYS what he asked to be told, in his words (INI-090 S1 F4:
    never an instruction to the agent wrapped around them)."""
    d = data if isinstance(data, dict) else {}
    when = str(d.get("schedule") or d.get("when") or "").strip()
    what = str(d.get("commitment") or d.get("prompt") or d.get("task") or "").strip()
    name = str(d.get("name") or "").strip()
    if not any(d.get(k) for k in ("notice_at", "before")) and _instant(when) is None:
        if (rep := str(d.get("repeat") or "").strip()) and _cadence(when) != "interval":
            when = f"every {rep}"                         # the old brief's `repeat`: an interval, as it always was
        return write(what, when, name), "started"
    slots = {"notice_at": when, **d} if when and not d.get("notice_at") else d
    b = bound(slots)
    if b["verdict"] != "met":
        return {"ok": False, "error": b["why"]}, b["verdict"]
    return write(what, b["at"], name), b["verdict"]


def _cadence(spec: str) -> str:
    """The type the scheduler's own parser reads in `spec` (`once`, `interval`, `cron`), "" when none."""
    from nucleo.pulse import scheduler
    return str((scheduler.parse_schedule(spec) or {}).get("type") or "")


#: The hour a notice rings when its slots give a day and no hour — the card's own rule for an all-day item.
DAY_HOUR = "09:00"


def _hour_of(text: str) -> tuple[int, str, str] | None:
    """`(hour, minutes or "", "a"/"p"/"")` when the slot holds an HOUR and nothing else — `8`, `08:30`, `17h`, `17h30`,
    `8am`, `5 p.m.` — else None. A format, read by its shape: no word of any language."""
    s, mer = str(text or "").strip().lower(), ""
    for end in ("a.m.", "p.m.", "am", "pm"):
        if s.endswith(end):
            s, mer = s[: -len(end)].strip(), end[0]
            break
    for sep in (":", "h", "."):
        if sep in s:
            h, _sep, mm = s.partition(sep)
            break
    else:
        h, sep, mm = s, "", ""
    if not (h.isdigit() and len(h) <= 2 and int(h) <= 23) or (mm and not (mm.isdigit() and len(mm) == 2 and int(mm) <= 59)):
        return None
    return int(h), mm or ("00" if sep else ""), mer


def instant_of(day: str, hour: str, now: _dt.datetime | None = None) -> str:
    """`YYYY-MM-DD HH:MM` from a day slot and an hour slot, or "" — the door then ASKS. A slot that is not a day or
    not an hour is not read as one (the card's writers default an unread day to today: right for a draft he sees,
    wrong for a notice that rings unseen). A missing slot takes the card's own (today · `DAY_HOUR`) only while the
    instant that leaves is still AHEAD: «at 8» said at 15:00 names no day, and five minutes from now is not it."""
    if not (day or hour):
        return ""
    now = now or past._clock()                                # ONE clock for the day it names and for «still ahead»
    whole = _instant(day) if len(day) > 10 else None          # the day slot carrying the whole instant
    if whole is not None and not hour:
        return whole.strftime("%Y-%m-%d %H:%M")
    from . import when as _when
    hh = DAY_HOUR
    if hour:
        read = _hour_of(hour)
        if read is None:
            return ""
        h, mm, mer = read
        if not (mm or mer):
            hh = _when._resolve_time(str(h), DAY_HOUR)        # a bare number: the card's own rule for it
        else:
            hh = f"{(h % 12 + 12 if mer == 'p' else h % 12 if mer == 'a' else h):02d}:{mm or '00'}"
    d = _when._read_date(day, hh, now) if day else _when._today(now)
    at = _instant(f"{d} {hh}") if d else None
    if at is None or (not (day and hour) and at <= now):
        return ""
    return f"{d} {hh}"


def in_the_cards_shape(payload: dict, now: _dt.datetime | None = None) -> dict:
    """The notice's slots, read from the shape every other write of this card takes (`date` + `time`, `title`).

    Measured 2026-11-16: «Remind me tomorrow at 8am to water the plants» → `add_reminder {title, date, time}` — the
    slots `add_meeting` and `add_task` declare — and the door refused it for a missing `notice_at`. A day and an
    hour ARE the instant; a title IS what to tell him. Slots only: a payload with neither day nor hour still asks,
    and so does one whose day or hour is not one (`instant_of`)."""
    p = dict(payload) if isinstance(payload, dict) else {}
    if not (p.get("notice_at") or p.get("before")):
        at = instant_of(str(p.get("date") or p.get("day") or "").strip(),
                        str(p.get("time") or p.get("startTime") or p.get("at") or "").strip(), now)
        if at:
            p["notice_at"] = at
    if not str(p.get("commitment") or p.get("prompt") or "").strip():
        what = str(p.get("title") or p.get("text") or p.get("what") or "").strip()
        if what:
            p["commitment"] = what
    return p


#: The two slots a notice cannot be without, and the card's question when one is missing (H6). A missing one is asked,
#: never filled: «remind me on Monday at five» rang nothing he could name, and a reminder that says nothing is not one.
_ASKS = {(True, True): "widgets.agenda.notice_what_when", (True, False): "widgets.agenda.notice_what",
         (False, True): "widgets.agenda.notice_when"}


#: What a notice is CALLED in each language (`agenda.notice_names`, the pack's line): a «what» that is only that says
#: nothing — measured 3 of 4: «set a reminder on Monday at five» became `title: "Reminder"`, a row that told him nothing.
_NAMES = "agenda.notice_names"


def _what(p: dict) -> str:
    """What the notice says, or "" when it is missing or is only the notice's own name, in any language."""
    from i18n import langs
    what = str(p.get("commitment") or p.get("prompt") or "").strip()
    folded = " ".join(what.casefold().strip(" .,;:!¡?¿«»\"'").split())
    names = {str(n).casefold() for code in langs.LANGUAGES for n in (langs.words(_NAMES, code) or ())}
    return "" if folded in names else what


def entry_name(p: dict) -> str:
    """The name its scheduler entry (and the agenda's row) carries: what he asked (V2-950 B3)."""
    return str(p.get("name") or _what(p)).strip()[:80]


def _a_add_reminder(action, payload, db, _extra) -> dict:
    """The agenda's `add_reminder`: a notice with no appointment — WHAT it says (`commitment`, or the card's `title`) and
    its moment in `notice_at` (or `before` + `commitment_at`, or the card's own `date` + `time`). A missing one →
    `asked`, never guessed from words nor filled with a placeholder."""
    p = in_the_cards_shape(payload)
    no_what, no_when = not _what(p), not (p.get("notice_at") or p.get("before"))
    if no_what or no_when:
        return {"ok": False, "verdict": "asked", "say": _ASKS[(no_what, no_when)],     # the question is the card's
                "error": "missing " + " and ".join(n for n, m in (("what to say (commitment)", no_what),
                         ("a moment to ring at (notice_at, or a date and a time)", no_when)) if m)}
    from nucleo.circuit import later
    what, name = _what(p), entry_name(p)

    def write(say, when, title=""):                # ONE row door: the same thing at the same time asked again is it
        got = later.schedule("say", when, say=say, title=title)
        return {**got, "id": got.get("task"), "display": got.get("when") or ""}
    r, verdict = schedule(write, {**p, "commitment": what, "name": name})
    return {"ok": bool(r.get("ok")), "verdict": verdict, "display": r.get("display") or "",
            **({"existed": True, "say": "widgets.agenda.notice_already"} if r.get("existed") else {}),
            **({"id": r["id"], "num": r.get("num"), "name": name} if r.get("ok") and r.get("id") else {}),   # its row
            **({} if r.get("ok") else {"error": r.get("error") or "not scheduled"})}
