"""widgets/field_types.py — ONE conversion of a call's values by the TYPE its action declares (`types` in the manifest).

Manifest payloads are prose (`"allDay": "true si es de todo el día"`), so a value that arrives as text — a worker's
`allDay=false` argument, a JSON file that wrote `"false"`, a model that quoted a boolean — was read by the card's own
truthiness: `"false"` is a non-empty string, and the meeting was stored all-day with its time lost. An action now
declares the fields that are not text (`"types": {"allDay": "bool"}`), and the one door every caller crosses
(`server_api._dispatch`) converts them once, here. `false`, `0`, `no` and an empty value are never true; a text it
cannot read as the declared type is left as it came, for the card's own refusal to say so. A typed field that arrives
null or empty is an ABSENT field — removed, so the handler decides as it did when it was omitted (`set_favorite` with
no `favorite` stars, `set_flag` with no `on` sets): only an explicit `false`/`0`/`no` is false.

The same declaration says when a value FILLS its field (`filled`, V2-919 M1): a field declared `list` holds at least one
non-blank item, a `bool` holds a value that reads as one, and an undeclared field is text — a non-blank string (a
number the card reads, such as a list position, counts). A value of the wrong kind fills nothing: it is asked, never
sent. Every reader of «does this slot have a value» on a leaving act crosses this one function.

A type may also be a VALUE SET (`"types": {"order": ["latest", "relevance"]}`): the values the action reads, and
nothing else — no list of other words for them, which would only grow. Case, spaces and hyphens do not tell two values
apart (`coerce` writes the declared one); a value the set does not hold is never read as the default in silence — the
contract refuses it, naming the field and its values (`unknown_value`), and the caller calls again with one. Measured: `youtube.search {order: "newest"}` ran as relevance and yesterday's video
came first.

A field declared `day` (H7) holds a date with its weekday in a neutral CODE (`thu 2026-12-10`, the DAYS block's own
form): the door reads no words. It CHECKS with the calendar that the code and the date are the same day — a date that
is not the weekday he named is refused (`day_mismatch`, no spoken line: the caller calls again) — and hands the owner
the date (`coerce` drops the code). Anything else (a bare date, his words) goes to the owner as it came: resolving a
day with its hour is the owner's (the agenda's `at=` rule). Measured: «el jueves» stored as Wednesday.

A field declared `notice` says when an item's notice rings: a dated INSTANT in the day form, read only as a `day` is
(`coded_day`: the weekday code is what catches a miscounted day, so an ISO `YYYY-MM-DDTHH:MM` or a bare date is refused,
as for a day), an HOUR (`HH:MM`) on the item's own day — the owner knows the day, and it is the form he says it in — or a LEAD before the item — minutes (`30`, `30m`), hours (`1h`) or days (`1d`) — read as a number and a unit, no words,
optionally with the hour it rings at (`1d 20:00`: the day before, at 20:00), so a notice relative to its item never
becomes a date the model computes. At a model's
door any other value is refused by format; the owner reads the lead from the item (`lead_minutes`). Measured: `remind:
"60"` was read as «at its own hour» and the notice rang when the appointment began.
"""
from __future__ import annotations


from loguru import logger

def declared(wid: str, action: str) -> dict:
    """`{field: type}` the action declares ({} when none)."""
    try:
        from widgets import runtime
        spec = ((runtime.get(str(wid).split("::", 1)[0]) or {}).get("actions") or {}).get(action) or {}
        types = spec.get("types") if isinstance(spec, dict) else None
        return {str(k): (v if isinstance(v, list) else str(v)) for k, v in types.items()} if isinstance(types, dict) else {}
    except Exception as e:  # noqa: BLE001 — an unread declaration converts nothing
        logger.debug(f"field_types: {wid}:{action} unread ({e!r})")
        return {}


#: The kinds a manifest's `types` may declare. `bool` is converted at the widget door (`coerce`); `list` is read only
#: (`filled`) — the card turns its items into what it needs.
BOOL, LIST, DAY, NOTICE = "bool", "list", "day", "notice"
#: a lead's units, in minutes: a format, like the weekday codes
_LEAD_UNITS = {"m": 1, "h": 60, "d": 1440}


def lead_minutes(value) -> int | None:
    """The minutes before its item a notice LEAD names (`30`, `30m`, `1h`, `1.5h`, `1d`), or None for any other value."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    t = str(value).strip().lower()
    unit = t[-1] if t[-1:] in _LEAD_UNITS else ""
    num = t[:-1].strip() if unit else t
    n = float(num) if num.replace(".", "", 1).isdigit() else -1.0
    return int(round(n * _LEAD_UNITS[unit or "m"])) if n >= 0 else None


def lead_at(value) -> tuple[int, str] | None:
    """A notice LEAD, optionally with the hour it rings at: `1d 20:00` = one day before the item, at 20:00. Returns
    `(minutes, "HH:MM" or "")`, or None for any other value — by format, never by words. The hour goes only with whole
    days (`Nd HH:MM`): with minutes or hours it could ring after its item, so it is no lead."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    lead, _, hour = str(value).strip().partition(" ")
    minutes = lead_minutes(lead)
    days = lead.lower().endswith("d") and lead[:-1].isdigit() and int(lead[:-1]) > 0   # `0d HH:MM` is `HH:MM`
    if minutes is None or (hour.strip() and not (days and _hour(hour.strip()))):
        return None
    return minutes, hour.strip().zfill(5) if hour.strip() else ""


def _in_form(kind, value) -> bool:
    """Is `value` in the form a `day` or `notice` field takes (the coded day — its only dated form; for a notice, also an
    hour on its item's day or a lead, with its hour or not)?"""
    return bool(coded_day(value)) or (kind == NOTICE and isinstance(value, (str, int, float)) and not isinstance(value, bool)
                                      and (_hour(str(value).strip()) or lead_at(value) is not None))


def filled(wid: str, action: str, key: str, value) -> bool:
    """Does `value` fill the field `key` of this action, read by the field's DECLARED kind (`types`)?"""
    kind = declared(wid, action).get(str(key or ""), "")
    if kind == LIST:      # a non-blank text is ONE item (the card splits the names it carries)
        return (isinstance(value, (list, tuple)) and any(_item(x) for x in value)) or _item(value) and isinstance(value, str)
    if kind == BOOL:
        return isinstance(as_bool(value), bool) if value is not None else False
    if isinstance(value, bool) or value is None:
        return False
    if isinstance(value, (int, float)):
        return True
    return isinstance(value, str) and bool(value.strip())


def keeps(wid: str, action: str, key: str, held) -> bool:
    """Is the value a row already HOLDS for this field beyond replacing? A field declared a list that already has
    people is never replaced by anything that arrives later — his answer, nor the answering turn's own call: the one
    rule both of them read (V2-919 audit)."""
    return declared(wid, action).get(str(key or "")) == LIST and filled(wid, action, key, held)


def as_declared(wid: str, action: str, payload):
    """The payload with every field declared a list holding a list: a non-blank text becomes its one item (a new
    dict; the caller's is untouched). What the hand-off keeps on a row is the declared shape, never the call's."""
    if not isinstance(payload, dict):
        return payload
    out = dict(payload)
    for key, kind in declared(wid, action).items():
        if kind == LIST and isinstance(out.get(key), str) and out[key].strip():
            out[key] = [out[key].strip()]
    return out


def _item(x) -> bool:
    """One item of a list field: a non-blank text, or a row the card names (a contact by its id)."""
    return (isinstance(x, str) and bool(x.strip())) or (isinstance(x, dict) and bool(x))


def _spelling(value) -> str:
    """One spelling of a declared value: case, spaces and hyphens do not tell two values apart."""
    return "_".join(str(value).strip().lower().replace("-", " ").split())


def value_of(values: list, value) -> str | None:
    """The declared value `value` is, read by `_spelling`, or None when the set holds none."""
    word = _spelling(value)
    return next((str(v) for v in values if _spelling(v) == word), None)


def unknown_value(wid: str, action: str, payload) -> tuple[str, list[str]] | None:
    """`(field, declared values)` for the first field of a value set that arrived holding none of them; None otherwise.
    An absent or empty value is not this rule's: the handler's own default, as when omitted."""
    if not isinstance(payload, dict):
        return None
    for key, kind in declared(wid, action).items():
        val = payload.get(key)
        if not isinstance(kind, list) or val is None or not str(val).strip():
            continue
        if value_of(kind, val) is None:
            return key, [str(v) for v in kind]
    return None


#: The weekday codes a day field carries, Monday first (`date.weekday()`): a format, like the date beside it.
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _date(s: str):
    """The day a `YYYY-MM-DD` names, or None (another shape, or no day: a 31st of June)."""
    import datetime as _dt
    day = None
    try:
        day = _dt.date.fromisoformat(s) if isinstance(s, str) and len(s) == 10 else None
    except ValueError:
        day = None             # the parser's answer «no day», not a failure
    return day


def _hour(s: str) -> bool:
    import datetime as _dt
    ok = False
    try:
        ok = len(s) <= 5 and bool(_dt.time.fromisoformat(s.zfill(5)))
    except ValueError:
        ok = False             # the parser's answer «no hour», not a failure
    return ok


def coded_day(value) -> tuple[str, str, str] | None:
    """`(weekday code, YYYY-MM-DD, " HH:MM" or "")` when `value` is in the coded form; None otherwise. `T` between
    the date and the hour (`wed 2026-12-09T18:00`) is the ISO separator, read as the space: the code is still checked."""
    t = value.split() if isinstance(value, str) else []
    if len(t) == 2 and len(t[1]) > 11 and t[1][10] in "Tt":
        t = [t[0], t[1][:10], t[1][11:]]
    ok = len(t) in (2, 3) and t[0].lower() in WEEKDAYS and _date(t[1]) and (len(t) == 2 or _hour(t[2]))
    return (t[0].lower(), t[1], " " + t[2] if len(t) == 3 else "") if ok else None


def _weekday_of(iso: str) -> str:
    """The weekday code of a `YYYY-MM-DD`, or "" when it names no day (a 31st of June is no day, never an error)."""
    d = _date(iso)
    return WEEKDAYS[d.weekday()] if d else ""


#: How a day field is written, said ONCE where every model that fills one reads its days (`days`): the form travels
#: with the list, so the first dated call already carries it (INI-083 #651, the Advisor's option C).
DAY_FORM = "a day field is `<code> YYYY-MM-DD[ HH:MM]`: code = the weekday HE said, else both from this list, never computed"


#: How a notice field is written, said ONCE (INI-083, after #665 measured red: the lead existed and no model chose it,
#: because no reader said it): as he said it — relative to its item, a lead; a day he named, the coded day. Read by
#: every model-facing key line that offers a notice key (`key_line`) and by the notice refusal (`model_form`).
NOTICE_FORM = ("a notice is as he said it: relative to its item, a lead (`30`, `1h`, `1d`, `1d 20:00` = the day "
               "before at 20:00); an hour on its day, `HH:MM`; a day he NAMED, a day field")


def mark(key, types: dict | None) -> str:
    """`(day)` / `(notice)` for a key its act types so, else "": the one mark, beside the key (`key_line`) or before
    its prose (the worker's card)."""
    kind = (types if isinstance(types, dict) else {}).get(key)
    return f"({kind})" if kind in (DAY, NOTICE) else ""


def key_line(keys, types: dict | None) -> tuple[str, bool]:
    """`(title·date (day)·remind (notice), has a notice)`: the keys an act offers, each typed `day` or `notice` marked
    with its type so the form maps to the key — the one renderer of a key line (INI-083, the typed key line). The
    mark is beside the key, never part of it: the key the model writes stays the declared one."""
    types = types if isinstance(types, dict) else {}
    marked = [f"{k} {m}".rstrip() for k in keys for m in [mark(k, types)]]
    return "·".join(marked), any(types.get(k) == NOTICE for k in keys)     # a type may be a list of values


def days(now: float, ahead: int = 7) -> str:
    """The form (`DAY_FORM`), then today and the next `ahead` days as a day field takes them (`…: today sat 2026-12-05;
    sun 2026-12-06; …`): a named day is a lookup, never arithmetic. The one list every model that fills a day field
    reads (manager and worker)."""
    import time
    return f"{DAY_FORM}: " + "; ".join(("today " if n == 0 else "") + f"{WEEKDAYS[d.tm_wday]} {time.strftime('%Y-%m-%d', d)}"
                     for n, d in enumerate(time.localtime(now + i * 86400) for i in range(ahead + 1)))


def code_near(code: str, date: str) -> str:
    """The date the weekday `code` names in the week of the written `date` (three days each side), or "" — the day
    his weekday points at next to the date the model wrote, never one counted from today."""
    import datetime as _dt
    d = _date(date)
    return (d + _dt.timedelta(days=(WEEKDAYS.index(code) - d.weekday() + 3) % 7 - 3)).isoformat() \
        if d and code in WEEKDAYS else ""


def uncoded_day(wid: str, action: str, payload) -> tuple[str, str] | None:
    """`(field, value)` for the first declared day field that came in another form than the coded one — a bare date,
    a word, anything. Only a MODEL's call is held to the form (`model_form`); a picker's date asserts no day."""
    if not isinstance(payload, dict):
        return None
    for key, kind in declared(wid, action).items():
        val = payload.get(key)
        if kind in (DAY, NOTICE) and val is not None and str(val).strip() and not _in_form(kind, val):
            return key, str(val)
    return None


def day_mismatch(wid: str, action: str, payload) -> tuple[str, str, str, str] | None:
    """`(field, weekday code, date, that date's weekday)` for the first day field whose code is not its date's weekday
    (or whose date is no day); None otherwise. The calendar decides; no word is read."""
    if not isinstance(payload, dict):
        return None
    for key, kind in declared(wid, action).items():
        if kind in (DAY, NOTICE) and (got := coded_day(payload.get(key))) and got[0] != _weekday_of(got[1]):
            return key, got[0], got[1], _weekday_of(got[1]) or "no day"
    return None


def as_bool(value):
    """The boolean a value means, or the value itself when it means none."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    t = str(value).strip().lower()
    # the spellings of a DECLARED boolean value — a type parse of the field, not a reading of his words
    return True if t in ("true", "1", "yes", "y", "sí", "si", "on") else \
        False if t in ("false", "0", "no", "n", "off") else value


def coerce(wid: str, action: str, payload):
    """The payload with every declared non-text field converted once (a new dict; the caller's is untouched)."""
    types = declared(wid, action)
    if not types or not isinstance(payload, dict):
        return payload
    out = dict(payload)
    for key, kind in types.items():
        if key not in out or not (kind in (BOOL, DAY, NOTICE) or isinstance(kind, list)):
            continue
        if out[key] is None or (isinstance(out[key], str) and not out[key].strip()):
            out.pop(key)                       # null / empty: absent — the handler's own default, as when omitted
        elif kind in (DAY, NOTICE):            # the coded form that agrees: its date (and hour); a lead as it came
            got = coded_day(out[key])
            if got and got[0] == _weekday_of(got[1]):
                out[key] = got[1] + (f" {got[2].strip().zfill(5)}" if got[2] else "")
        elif isinstance(kind, list):           # the declared value written as declared; an unknown one left as it came
            out[key] = value_of(kind, out[key]) or out[key]
        else:
            out[key] = as_bool(out[key])
    return out


def _week(date: str) -> str:
    """`; the week around it: thu 2027-01-14; fri 2027-01-15; …` (three days each side, in DAYS' form), or "" when
    `date` names no day: the rows the model picks his weekday from, beside the date it wrote (INI-083, measured
    against form + rule alone and kept)."""
    import datetime as _dt
    d = _date(date)
    rows = (d + _dt.timedelta(days=i) for i in range(-3, 4)) if d else ()
    return "; the week around it: " + "; ".join(f"{WEEKDAYS[x.weekday()]} {x.isoformat()}" for x in rows) if d else ""


def _day_help(code: str, date: str) -> str:
    """What to change in a day field that is wrong, with the data to change it right: the real weekday of the date and
    the code's date in the week of that date (`code_near`) — and the rule: the half he did not say is the one to
    correct; when he said both, they disagree and he is asked which."""
    real, near = _weekday_of(date), code_near(code, date)
    dates = f"{code} in that week is {near}; " if near else ""
    return (f"{dates}{date} is {real or 'no day'} — correct the half he did NOT say; if he said both, ask him which"
            f"{_week(date)}. This refusal is not his to hear")


def model_form(widget_id: str, action: str, payload: dict | None) -> dict | None:
    """The refusal for a MODEL's call whose day field is not in the coded form (`uncoded_day`) — a bare
    date or words — or None. Read at the doors a model writes through (`server_api.brain_action`, `would_refuse`);
    the funnel every caller shares (`_dispatch`) never reads it, so a button's bare date still saves. Silent: the
    caller calls again; nothing is said to him."""
    wid, act = str(widget_id or "").strip().lower(), str(action or "").strip()
    try:
        from .contract import fold_aliases
        off = uncoded_day(wid, act, fold_aliases(wid, act, payload))
    except Exception as e:  # noqa: BLE001 — unread: the funnel's own rules still decide
        __import__("loguru").logger.debug(f"field_types.model_form unreadable for {wid}:{act} ({e!r})")
        return None
    if not off:
        return None
    field, val = off
    # the FORM and its rule only — no fact, no value: the code is the second source of the check only when it is the
    # weekday he said; a refusal that resolves it turns the check into a copy (the fact comes by `day_mismatch`, once
    # the model has committed to both halves)
    notice = f"{NOTICE_FORM}; " if declared(wid, act).get(field) == NOTICE else ""     # most notices need no date
    from .contract import DAY_FORM as _REFUSED
    week = _week((val.split() or [""])[0].split("T")[0])
    return {"ok": False, "error": _REFUSED, "field": field, "widget": wid, "action": act,
            "detail": f"`{act}` on `{wid}`: `{field}` «{val}» is not a coded day — {notice}{DAY_FORM}{week}. "
                      f"This refusal is not his to hear. Nothing was done."}


#: an act's keys that only its card's own SCREEN writes (`"screen_only": ["box_key", …]` beside `payload`): never in
#: `payload`, so never offered to a model (`brief._payload_keys`, a refusal's declared payload); accepted by the funnel
#: every caller shares (`contract.undeclared` counts them), refused at the doors a model writes through (`screen_key`)
SCREEN_ONLY = "screen_only"


def screen_keys(spec) -> frozenset:
    """The keys an action spec declares as its screen's own (empty when none)."""
    keys = spec.get(SCREEN_ONLY) if isinstance(spec, dict) else None
    return frozenset(str(k) for k in keys) if isinstance(keys, list) else frozenset()


#: set only while a call HIS HAND wrote runs — a task for later whose provenance is `hand` (written only by the screen's
#: own route, kept on the task: `circuit.later`), fired at its time: on that call the screen's own keys are his
_HIS_HAND = __import__("contextvars").ContextVar("zaelar_his_hand", default=False)


def his_hand():
    """`with field_types.his_hand(): …` — the held call that runs inside is the one his hand wrote."""
    import contextlib

    @contextlib.contextmanager
    def _cm():
        token = _HIS_HAND.set(True)
        try:
            yield
        finally:
            _HIS_HAND.reset(token)
    return _cm()


def screen_key(widget_id: str, action: str, payload: dict | None) -> dict | None:
    """The refusal for a MODEL's call that carries a key only the card's screen writes, or None — the `model_form`
    split: read at the model's doors (`brain_action`, `contract.would_refuse`), never in `_dispatch`. Silent: the
    caller calls again with what the act offers; nothing is said to him."""
    if _HIS_HAND.get():                  # the call his hand wrote: its screen keys are his (never a model's)
        return None
    wid, act = str(widget_id or "").strip().lower(), str(action or "").strip()
    try:
        from widgets import runtime
        spec = ((runtime.get(wid.split("::", 1)[0]) or {}).get("actions") or {}).get(act) or {}
    except Exception as e:  # noqa: BLE001 — unread: the funnel's own rules still decide
        logger.debug(f"field_types.screen_key unreadable for {wid}:{act} ({e!r})")
        return None
    hit = sorted(k for k in (payload if isinstance(payload, dict) else {}) if k in screen_keys(spec))
    if not hit:
        return None
    from .contract import FIELD_UNKNOWN
    takes = ", ".join(spec.get("payload") or {}) if isinstance(spec.get("payload"), dict) else ""
    return {"ok": False, "error": FIELD_UNKNOWN, "field": hit[0], "widget": wid, "action": act,
            "detail": f"`{act}` on `{wid}`: «{', '.join(hit)}» is written by the card's own screen only — it takes "
                      f"{{{takes}}}; say nothing to him about it. Nothing was done."}
