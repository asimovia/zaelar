"""Our acts in TIMELINE, each drawn from its receipt in the book (T-conv-design-review §9.2, EFFECTS) — pure.

ONE drawer: an act of ours is a line of what ended, in its place by time, read off the gateway's book (the `effect`
items): its verdict as the book holds it now, the act and its fields as they were given, the handle its receipt
returned, and for a refusal the door's code and the field it named. The line follows the book: an unknown settled
later is drawn as what it became.

Drawn: every act since the fold point, newest `effects_max` — but for one whose receipt declares a class that leaves
nothing lasting (`TRANSIENT`: a screen shown, a read, a setting of the moment) and that went through; refused or
unknown, it is drawn whatever its class. An act with no class is drawn. One still in course is OPEN's, not here. A settled row with no `kept` fields is from
before the book kept them: not drawn (its old line, if it had one, is in a fold already). A value longer than
`VALUE_CHARS` is drawn as its key and length: free text (a message body, a note) is in TIMELINE already as words,
and it is the one field that is long.
"""
from __future__ import annotations

import json

from conversation.ports import ACT_CLASS, ACT_HANDLE, FIELD, REFUSED, RELIEVED, TRANSIENT

VALUE_CHARS = 60
#: the book's state of an act → the line's verdict; a settled act's own read-back (`done`) refines «done»
STATES = {"withdrawn": "not sent", "rejected": "not done", "submission_unknown": "unknown", "unresolved": "unknown"}
DONE = {"met": "done", "started": "started", "unverifiable": "done, unverified", "unmet": "not done",
        RELIEVED: "changed since by him"}


def _value(v) -> str:
    text = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str)
    return " ".join(text.split())


def fields(args: dict) -> list[str]:
    """The call's fields as given, a payload's flattened one level, in the order given: `key: value`, or `key: <n
    chars>` for a value too long to be one he corrects."""
    out = []
    for k, v in (args or {}).items():
        for key, val in (v.items() if isinstance(v, dict) else [(k, v)]):
            text = _value(val)
            out.append(f"{key}: {text}" if len(text) <= VALUE_CHARS else f"{key}: <{len(text)} chars>")
    return out


def verdict(row: dict) -> str:
    d = row.get("data") or {}
    if row.get("state") == "provider_accepted":
        return DONE.get(str(d.get("done") or "met"), "done")
    return STATES.get(str(row.get("state")), str(row.get("state")))


def line(row: dict) -> str | None:
    d = row.get("data") or {}
    kept = d.get("kept") if isinstance(d.get("kept"), dict) else None
    if row.get("state") not in STATES and row.get("state") != "provider_accepted":
        return None                             # in course: OPEN names it
    if kept is None and row.get("state") in ("provider_accepted", "rejected"):
        return None
    kept = kept or {}
    if row.get("state") == "provider_accepted" and kept.get(ACT_CLASS) in TRANSIENT:
        return None
    parts = [verdict(row), str(d.get("tool") or "act"), *fields(d.get("args") or {})]
    if kept.get(ACT_HANDLE):
        parts.append(str(kept[ACT_HANDLE]))
    if kept.get(REFUSED):
        parts.append(" ".join(["refused", str(kept[REFUSED])] + ([str(kept[FIELD])] if kept.get(FIELD) else [])))
    return " · ".join(parts)


def lines(rows, since_ms: int, most: int) -> list[dict]:
    """The acts of the book since `since_ms` (the fold point) as lines of what ended: [{at, text, key}], oldest
    first, the newest `most`."""
    out = []
    for row in rows:
        at = int(row.get("updated_ms") or 0)
        if row.get("kind") != "effect" or at <= since_ms or (text := line(row)) is None:
            continue
        out.append({"at": at, "text": text, "key": f"act:{row['id']}"})
    return sorted(out, key=lambda e: e["at"])[-most:] if most > 0 else []
