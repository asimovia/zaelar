"""One declaration of action field types for the build check and all callers at server_api._dispatch.

Payload descriptions are prose. Only `types` selects a conversion. coerce removes null or blank converted
fields, preserves explicit false and leaves unreadable values for the owner to refuse. filled checks whether
a slot holds a value before a leaving action runs. An integer declaration documents the handler's input
without converting text or identifiers to numbers.

A value set lists its actual values. coerce writes the declared spelling and unknown_value refuses an
unknown choice. For a coded day, day_mismatch verifies the weekday before the owner receives the date and
optional time. The owner resolves other forms. A notice takes a coded instant, a clock time on the same
day or a lead with a unit. The model door checks those forms before dispatch.
"""
from __future__ import annotations

from contextlib import contextmanager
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
#: A field that holds a REPETITION RULE (`"types": {"repeat": "rule"}`): converted by no one here (the owner parses it);
#: declared so a day field that receives a rule is refused naming where a rule goes (`rule_fields`).
RULE = "rule"


def problem(actions: dict) -> str | None:
    if not isinstance(actions, dict):
        return "actions must map names to their declarations"
    for name, spec in actions.items():
        if not isinstance(spec, dict) or not isinstance(spec.get("payload", {}), dict):
            return f"action `{name}` needs an object with a payload object"
        slots = spec.get("slots", {})
        if not isinstance(slots, dict) or any(not isinstance(v, dict) or not isinstance(v.get("key"), str)
                or v.get("from") not in ("composed", "his_words", "reading", "card", "held")
                or v["key"] not in spec.get("payload", {}) for v in slots.values()):
            return f"action `{name}` slots need a declared payload key and a valid source"
        types = spec.get("types", {})
        if not isinstance(types, dict):
            return f"action `{name}` types must map field names to types"
        for key, kind in types.items():
            if kind not in (BOOL, LIST, DAY, NOTICE, RULE, "int") and not (
                    isinstance(kind, list) and kind and all(isinstance(v, str) and v.strip() for v in kind)):
                return f"action `{name}` has an unsupported type or empty value set for `{key}`"
    return None


def rule_fields(wid: str) -> list[str]:
    """`action.field` for every field this widget declares a `rule`, from its manifest (none: [])."""
    from widgets import runtime
    acts = (runtime.get(str(wid).split("::", 1)[0]) or {}).get("actions")
    return [f"{a}.{f}" for a in (acts if isinstance(acts, dict) else {})
            for f, k in declared(wid, a).items() if k == RULE]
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


def _in_form(kind, value) -> bool:
    """Is `value` in the form a `day` or `notice` field takes (the coded day — its only dated form; for a notice, also an
    hour on its item's day or a lead)?"""
    return bool(coded_day(value)) or (kind == NOTICE and isinstance(value, (str, int, float)) and not isinstance(value, bool)
                                      and (_hour(str(value).strip()) or lead_minutes(value) is not None))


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


#: In a value set, the mark that any OTHER value is kept as it came (`"category": ["work", …, "*"]`): only the declared
#: values mean something to the owner; another one is never refused — a refusal costs him a turn.
OPEN = "*"


def value_of(values: list, value, said: dict | None = None) -> str | None:
    """The declared value `value` is, read by `_spelling`, or None when the set holds none. `said`: each value's word in
    every language (`value_words`) — a value written in his language is that value, never a second one."""
    word = _spelling(value)
    return next((str(v) for v in values if _spelling(v) == word or word in {_spelling(w) for w in (said or {}).get(str(v), ())}),
                None)


def value_words(wid: str, field: str) -> dict:
    """{value: its words} for a value set, from every language's pack (`values.<widget>.<field>`: one word per value and
    language, the value's NAME there — never a list of other words)."""
    from i18n import langs
    out: dict = {}
    for spec in langs.supported():
        got = langs.words(f"values.{str(wid).split('::', 1)[0]}.{field}", code=spec.code, default={}) or {}
        for v, w in (got.items() if isinstance(got, dict) else []):
            out.setdefault(str(v), set()).add(str(w))
    return out


def unknown_value(wid: str, action: str, payload) -> tuple[str, list[str]] | None:
    """`(field, declared values)` for the first field of a value set that arrived holding none of them; None otherwise.
    An absent or empty value is not this rule's: the handler's own default, as when omitted."""
    if not isinstance(payload, dict):
        return None
    for key, kind in declared(wid, action).items():
        val = payload.get(key)
        if not isinstance(kind, list) or val is None or not str(val).strip():
            continue
        if OPEN not in kind and value_of(kind, val, value_words(wid, key)) is None:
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
            out[key] = value_of(kind, out[key], value_words(wid, key)) or out[key]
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
    notice = "a notice is a lead before the item (`1d`, `1h`, `30`), an hour on its day (`HH:MM`) or a dated " \
             "instant; " if declared(wid, act).get(field) == NOTICE else ""     # most notices need no date
    from .contract import DAY_FORM as _REFUSED
    week = _week((val.split() or [""])[0].split("T")[0])
    takers = [] if any(_date(t[:10]) for t in str(val).split()) else rule_fields(wid)   # no day in it: words or a rule
    rule = (f" If it is a rule that repeats, it goes in {' or '.join(f'`{t}`' for t in takers)} of this widget, "
            f"with the day field its first day.") if takers else ""
    return {"ok": False, "error": _REFUSED, "field": field, "widget": wid, "action": act,
            "detail": f"`{act}` on `{wid}`: `{field}` «{val}» is not a coded day — {notice}{DAY_FORM}{week}. "
                      f"This refusal is not his to hear. Nothing was done.{rule}"}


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


@contextmanager
def his_hand():
    """`with field_types.his_hand(): …` — the held call that runs inside is the one his hand wrote."""
    token = _HIS_HAND.set(True)
    try:
        yield
    finally:
        _HIS_HAND.reset(token)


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
