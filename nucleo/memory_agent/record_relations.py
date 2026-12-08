"""WHEN a record happens and WHO is in it, as its collection declares them (INI-084 step 1).

A collection that declares a `record` may add, on the same declaration:

    "time":    {"clock": "wall", "day": "date", "start": "startTime", "end": "endTime", "allDay": "allDay",
                "series": "repeat"}
    "time":    {"clock": "instant", "start": "at"}                       # an instant: `start` holds its epoch
    "people":  {"field": "attendees", "of": "contact", "edge": "attendee"}
    "people":  {"field": ["contactId", "reached"], "of": "contact", "edge": "to", "ids": true}
    "occurs":  "<module of its own folder>"      # occurs(row, start, end) → [[s, e]…]: the days an open series falls on
    "resolve": "<module of its own folder>"      # resolve(name) → {verdict, ids, names, by}: who a said name is

`clock` is `wall` (a calendar time with no zone, what the card shows) or `instant` (a moment: `start` holds its
epoch, a minute long when no `end`). A row whose `series` field is set
is an OPEN series: memory keeps its first start and asks the piece's `occurs` which days it falls on. Each person is
resolved by the `resolve` of the collection whose kind is `of`; that verdict, never one recomputed here, says who
vouches for the edge: ONE match on his exact word → `door`, one by anything looser → `deduced`, several or none → no
edge, counted as unresolved. `said` is kept for when he points at the person himself. `field` may name several
fields. With `ids` the fields hold the person's id itself (the piece knew WHO, not a name): tied by our door, never
resolved again.

The two readers memory asks (`recall(who=, on=)`) are registered here: memory knows no piece.
"""
from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor

from loguru import logger

#: How long a piece's `resolve` / `occurs` may take, each call.
RESOLVE_WAIT_S, OCCURS_WAIT_S = 2.0, 1.0
#: A piece's time with no clock declared is wall time (what its card shows).
WALL = "wall"
_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="occurs")


def _decl() -> list[tuple[str, str, dict, str]]:
    from nucleo.memory_agent import records
    return records.declared_with_ids()


def _by_kind(kind: str, key: str) -> tuple[str, str, dict, str] | None:
    for wid, coll, rec, idf in _decl():
        if str(rec.get("kind") or "") == kind and rec.get(key):
            return wid, coll, rec, idf
    return None


def declare(rec: dict) -> None:
    """Tell memory that `rec`'s entries have a time (read by its clock) and/or people (joined by its edge type)."""
    from memory import api as memory
    t = rec.get("time") if isinstance(rec.get("time"), dict) else None
    p = rec.get("people") if isinstance(rec.get("people"), dict) else None
    if t or p:
        memory.declare_entries(str(rec.get("kind") or ""), clock=str(t.get("clock") or WALL) if t else "",
                               edge=str((p or {}).get("edge") or ""))


def resolve(kind: str, name: str) -> dict:
    """{verdict, ids, names, by} from the `resolve` of the collection of `kind`; `none` when it has none."""
    from widgets import hooks
    got = _by_kind(kind, "resolve")
    if not got:
        return {"verdict": "none", "ids": [], "names": []}
    out = hooks.call(got[0], "resolve", name, wait=RESOLVE_WAIT_S, module=str(got[2]["resolve"]))
    return out if isinstance(out, dict) else {"verdict": "none", "ids": [], "names": []}


def when(row: dict, rec: dict) -> tuple[tuple | None, str, bool]:
    """(interval, clock, open series) of `row` as its collection declares its time."""
    from memory import api as memory
    t = rec.get("time") if isinstance(rec.get("time"), dict) else None
    if not t:
        return None, "", False
    clock = t.get("clock") if t.get("clock") in memory.TIME_CLOCKS else WALL
    if clock != WALL:
        return _instant(row.get(t.get("start") or ""), row.get(t.get("end") or "")), clock, False
    got = memory.wall_interval(str(row.get(t.get("day") or "") or ""), str(row.get(t.get("start") or "") or ""),
                           str(row.get(t.get("end") or "") or ""), bool(row.get(t.get("allDay") or "")))
    return got, clock, bool(t.get("series") and row.get(t["series"]))


def _instant(start, end) -> tuple[int, int] | None:
    """[start, end) of a moment given as epochs; a minute when it has no end; None when `start` is no number."""
    num = (int, float)
    if not isinstance(start, num) or isinstance(start, bool):
        return None
    a, b = int(start), int(end) if isinstance(end, num) and not isinstance(end, bool) else 0
    return a, b if b > a else a + 60


def people(row: dict, rec: dict) -> tuple[dict, int]:
    """({edge type: [(slot, by)…]}, unresolved) of `row`'s people."""
    p = rec.get("people") if isinstance(rec.get("people"), dict) else None
    if not p or not p.get("edge"):
        return {}, 0
    kind, targets, unresolved = str(p.get("of") or ""), [], 0
    if p.get("ids"):          # the piece holds WHO: her id, vouched by the door that wrote it
        return {str(p["edge"]): [(f"{kind}:{i}", "door") for i in dict.fromkeys(_values(row, p))]}, 0
    for _, got in _each(row, p, resolve):
        if got.get("verdict") == "one" and got.get("ids"):
            targets.append((f"{kind}:{got['ids'][0]}", "door" if got.get("by") == "door" else "deduced"))
        else:
            unresolved += 1
    return {str(p["edge"]): targets}, unresolved


def named(row: dict, rec: dict, seen: dict | None = None) -> list[str]:
    """`row`'s people as the directory names them — by the SAME verdict that ties them in memory: one row →
    that person's name, anything else → the value as the source gave it. `seen` keeps a reader's verdicts
    across its rows."""
    p = rec.get("people") if isinstance(rec.get("people"), dict) else {}
    seen = {} if seen is None else seen

    def look(kind: str, n: str) -> dict:
        if (kind, n) not in seen:
            seen[kind, n] = resolve(kind, n)
        return seen[kind, n]
    return [(got.get("names") or [n])[0] if got.get("verdict") == "one" else n for n, got in _each(row, p, look)]


def _values(row: dict, p: dict) -> list[str]:
    """The non-empty values of the people field(s) `p` declares, in order."""
    fields = p.get("field") if isinstance(p.get("field"), list) else [p.get("field") or ""]
    out = []
    for f in fields:
        v = row.get(str(f or ""))
        out += [str(n).strip() for n in (v if isinstance(v, list) else [v]) if str(n or "").strip()]
    return out


def _each(row: dict, p: dict, look) -> list[tuple[str, dict]]:
    return [(n, look(str(p.get("of") or ""), n)) for n in _values(row, p)]


def placed(row: dict, rec: dict) -> dict:
    """What `place_entry` takes for `row`, with its signature (a change of any of it rewrites the placement)."""
    interval, clock, series = when(row, rec)
    rel, unresolved = people(row, rec)
    out = {"interval": interval, "clock": clock, "series": series, "relations": rel, "unresolved": unresolved}
    out["sig"] = hashlib.sha1(json.dumps(out, sort_keys=True, default=list).encode()).hexdigest()[:16]
    return out


def _who(name: str) -> dict:
    """Memory's `who` reader: the people `name` is, by every collection that resolves names."""
    for wid, _coll, rec, _idf in _decl():
        if rec.get("resolve"):
            kind = str(rec.get("kind") or "")
            got = resolve(kind, name)
            if got.get("verdict") == "one":
                return {"verdict": "one", "slots": [f"{kind}:{i}" for i in got.get("ids") or []],
                        "names": got.get("names") or []}
            if got.get("names"):
                return {"verdict": got.get("verdict") or "several", "slots": [], "names": got["names"]}
    return {"verdict": "none", "slots": [], "names": []}


def _occurs(slot: str, start: int, end: int):
    """Memory's `occurs` reader: the intervals the open series of `slot` has in [start, end), or None."""
    from widgets import hooks, rows
    kind, _, rid = str(slot or "").partition(":")
    got = _by_kind(kind, "occurs")
    if not got:
        return None
    wid, coll, rec, idf = got
    row = next((r for r in rows.select(wid, coll, None) if str(r.get(idf) or r.get("id") or "") == rid), None)
    if row is None:
        return None
    job = _POOL.submit(hooks.call, wid, "occurs", row, int(start), int(end), wait=OCCURS_WAIT_S,
                       module=str(rec["occurs"]))
    try:
        out = job.result(timeout=OCCURS_WAIT_S)      # its budget: past it the series is «not checked», never guessed
    except Exception as e:  # noqa: BLE001 — a timeout or a raise: «series not checked» in the answer
        logger.info(f"memory_agent.record_relations: {rec.get('kind')} series not checked ({e!r})")
        return None
    if out is hooks.NONE or not isinstance(out, (list, tuple)):
        return None
    return [(int(a), int(b)) for a, b in out]


def _register() -> None:
    try:
        from memory import api as memory
        memory.on_who(_who)
        memory.on_occurs(_occurs)
    except Exception as e:  # noqa: BLE001 — without them, recall(who/on) answers «nothing found»
        logger.debug(f"memory_agent.record_relations: readers not registered ({e!r})")


_register()
