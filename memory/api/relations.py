"""A record entry's WHEN and WHO: written by the record sync, read by `recall(who=, on=)` (INI-084 step 1).

Memory knows no piece. A collection declares that its entries have a time (`clock`) or people (an edge type); the
record sync places each entry (`place`) and registers two readers it owns:

  · `on_who(fn)`    — `fn(name) -> {verdict, slots, names}`: the people a said name is, by the declaring piece's own
                      resolver. One → its entries; several → the candidates, never the union of their entries.
  · `on_occurs(fn)` — `fn(slot, start, end) -> [(s, e)…] | None`: the days an OPEN series falls on, by its piece;
                      None means it could not be checked, and the answer says so instead of guessing.

Every relation comes back with who vouches for it (`by`): a `deduced` one informs and no door acts on it. An empty
answer names what it covers.
"""
from __future__ import annotations

import json
import threading
import time as _time

from .. import db as _db
from .. import edges as _edges
from .. import intervals as _iv, record_kinds as _rk

_hooks: dict = {}
_declared: dict[str, dict] = {}     # kind → {clock, edge}
_lock = threading.Lock()
#: Series checked per question at most (each asks its piece).
SERIES_MAX = 200


def on_who(fn) -> None:
    _hooks["who"] = fn


def on_occurs(fn) -> None:
    _hooks["occurs"] = fn


def declare(kind: str, *, clock: str = "", edge: str = "") -> None:
    """`kind`'s entries have a time read by `clock` and/or people joined by `edge` (never walked by the graph)."""
    with _lock:
        _declared[str(kind)] = {"clock": clock if clock in _iv.CLOCKS else "", "edge": str(edge or "")}
    if edge:
        _edges.declare(str(edge), walk=False)


def covers() -> list[str]:
    with _lock:
        return sorted(_declared)


def place(mid: int, *, interval: tuple | None = None, clock: str = "", series: bool = False,
          relations: dict | None = None, sig: str = "", unresolved: int = 0) -> int:
    """Set entry `mid`'s interval and REPLACE its relations (`{type: [(slot, by)…]}`, a slot read as its current
    row). Returns how many targets had no row YET (the signature is then not kept: the next pass places it again); a
    target whose slot only keeps invalidated rows is gone, never waited for: it is counted as unresolved."""
    db = _db.get_db()
    s, e = (interval or (None, None))[:2]
    missing = 0
    for type_, targets in (relations or {}).items():
        rows = []
        for slot, by in targets:
            r = db.query_one("SELECT id FROM memories WHERE slot=? AND valid=1 ORDER BY id DESC LIMIT 1", (slot,))
            if r:
                rows.append((int(r["id"]), by))
            elif db.query_one("SELECT 1 FROM memories WHERE slot=? LIMIT 1", (slot,)):
                unresolved += 1                      # her record is gone: nothing will ever come to place
            else:
                missing += 1
        _edges.relate(db, int(mid), type_, rows)
    keep = sig if not missing else ""
    db.execute("UPDATE memories SET starts=?, ends=?, clock=?, meta=json_set(CASE WHEN json_valid(meta) THEN meta "
               "ELSE '{}' END, '$.sig', ?, '$.series', ?, '$.unresolved', ?) WHERE id=?",
               (s, None if series else e, clock or None, keep, 1 if series else 0, int(unresolved), int(mid)))
    return missing


def _days(on: str) -> list[str] | None:
    """The days `on` names (at most 62); None when it names none it can read."""
    a, _, b = str(on or "").strip().partition("..")
    d0, d1 = _iv.day_of(a), _iv.day_of(b or a)
    if not (d0 and d1):
        return None
    from datetime import timedelta
    return [(d0 + timedelta(days=i)).isoformat() for i in range(min(62, max(0, (d1 - d0).days) + 1))]


def _when(r: dict, days: list[str]) -> tuple[list[str], bool]:
    """The days of `days` row `r` falls on, and whether that could be checked."""
    if not days:
        return [], True
    clock = r["clock"] or _iv.WALL
    spans = [(d, _iv.day_span(d, clock)) for d in days]
    if not r["series"]:
        return [d for d, sp in spans if sp and r["starts"] is not None and r["starts"] < sp[1]
                and (r["ends"] or r["starts"] + 1) > sp[0]], True
    fn = _hooks.get("occurs")
    a, b = spans[0][1], spans[-1][1]
    got = fn(r["slot"], a[0], b[1]) if fn and a and b else None
    if got is None:
        return [], False
    return [d for d, sp in spans if sp and any(s < sp[1] and e > sp[0] for s, e in got)], True


def _rows(where: str, params: tuple, limit: int) -> list[dict]:
    db = _db.get_db()
    q = (f"SELECT m.id, m.kind, m.text, m.slot, m.starts, m.ends, m.clock, "
         f"COALESCE(json_extract(m.meta,'$.series'),0) AS series, "
         f"COALESCE(json_extract(m.meta,'$.unresolved'),0) AS unresolved, {where} LIMIT ?")
    return [dict(r) for r in db.query(q, (*params, int(limit)))]


def read(who: str = "", on: str = "", k: int = 20) -> dict:
    """His entries with `who` among their people and/or on the days of `on` (YYYY-MM-DD or A..B), each record kind
    refreshed first like any record lane's read; twice, so an entry whose people the first round wrote is placed.

    A person with no day reads from today on, nearest first, plus her entries with no day at the end; what falls
    before today is only COUNTED (`before`, «N more fall before today»). The limit: a question about her past that
    names no day gets what is to come and that count, and needs a second call with `on=`."""
    for kind in _rk.kinds() * 2:
        _rk.fresh(_rk.LANE_PREFIX + kind)
    days, out = _days(on), {"lines": [], "covers": covers(), "candidates": [], "unresolved": 0, "unchecked": 0}
    if str(on or "").strip() and days is None:
        out["unread"] = str(on)                      # a day it cannot read is said, never read as «any day»
        return _text(out, who, on)
    days = days or []
    types = sorted({d["edge"] for d in _declared.values() if d["edge"]})
    bound, bp = "", ()
    if days:                                         # the day bound is SQL, for every question that names a day
        spans = [_iv.day_span(d, c) for d in (days[0], days[-1]) for c in _iv.CLOCKS]
        bound = " AND m.starts < ? AND (m.ends > ? OR COALESCE(json_extract(m.meta,'$.series'),0) = 1)"
        bp = (max(sp[1] for sp in spans if sp), min(sp[0] for sp in spans if sp))
    ahead = bool(who.strip()) and not days
    if ahead:                                        # a person and no day: from today on, nearest first (the past is on=)
        t0 = min(sp[0] for sp in (_iv.day_span(_time.strftime("%Y-%m-%d"), c) for c in _iv.CLOCKS) if sp)
        bound = " AND (m.ends > ? OR m.starts IS NULL OR COALESCE(json_extract(m.meta,'$.series'),0) = 1)"
        bp = (t0,)                                   # an entry with no day is hers too: shown last, never dropped
    if who.strip():
        fn = _hooks.get("who")
        got = fn(who) if fn else {"verdict": "none"}
        if got.get("verdict") != "one":
            out["candidates"] = list(got.get("names") or [])
            return _text(out, who, on)
        slots = list(got.get("slots") or [])
        out["with"] = str((got.get("names") or [who])[0])
        ph, tp = ",".join("?" * len(slots)) or "''", ",".join("?" * len(types)) or "''"
        vouch = 'e."by"'
        hers = (f"edges e JOIN memories m ON m.id=e.from_id JOIN memories t ON t.id=e.to_id WHERE m.valid=1 AND "
                f"t.valid=1 AND t.slot IN ({ph}) AND e.type IN ({tp})")
        src = hers + bound
        params = (*slots, *types, *bp)
        if ahead:
            out["before"] = _db.get_db().query_one(f"SELECT COUNT(DISTINCT m.id) AS n FROM {hers} AND "
                                                    f"m.ends <= ? AND COALESCE(json_extract(m.meta,'$.series'),0) = 0",
                                                    (*slots, *types, t0))["n"]
    elif days:
        vouch, src, params = "''", f"memories m WHERE m.valid=1 AND m.clock IS NOT NULL{bound}", bp
    else:
        return _text(out, who, on)
    cap = (4 if who.strip() else 20) * k + SERIES_MAX
    rows = _rows(f"{vouch} AS vouch FROM {src} ORDER BY m.starts IS NULL, m.starts{'' if days or ahead else ' DESC'}", params, cap + 1)
    if len(rows) > cap:                              # a cut is said with its count, never read as «nothing more»
        out["cut"] = (cap, _db.get_db().query_one(f"SELECT COUNT(DISTINCT m.id) AS n FROM {src}", params)["n"])
        rows = rows[:cap]
    out["more"] = 0
    for r in rows:
        hit, checked = _when(r, days)
        if not checked:
            out["unchecked"] += 1
        if days and not hit:
            continue
        if len(out["lines"]) >= k:
            out["more"] += 1
            continue
        out["unresolved"] += int(r["unresolved"] or 0) > 0     # of THIS answer's entries, never of the whole base
        when = hit[0] if hit else (_iv.as_day(r["starts"], r["clock"] or _iv.WALL) if r["starts"] is not None else "")
        out["lines"].append({"id": r["id"], "kind": r["kind"], "text": r["text"], "day": when, "by": r["vouch"] or "",
                             "line": f"- [{when or '?'} · {r['kind']}{' · by ' + r['vouch'] if r['vouch'] else ''} · "
                                     f"id {r['id']}] {r['text']}"})
    out["ahead"] = ahead
    return _text(out, who, on)


def _text(out: dict, who: str, on: str) -> dict:
    notes = []
    if out["candidates"]:
        notes.append(f"«{who}» is not one person: " + "; ".join(out["candidates"]) + " — ask which")
    if out["unresolved"]:
        notes.append(f"{out['unresolved']} entries have a person not tied to anyone")
    if out["unchecked"]:
        notes.append(f"{out['unchecked']} series not checked")
    if out.get("more") or out.get("cut"):
        out["shown"], out["total"] = len(out["lines"]), (out["cut"][1] if out.get("cut") else len(out["lines"]) + out["more"])
        seen = sorted(x["day"] for x in out["lines"] if x["day"])
        span = f", {seen[0]} … {seen[-1]}; the other {out['total'] - out['shown']} fall " + (
            f"after {seen[-1]}" if on or out.get("ahead") else f"before {seen[0]}") if seen else ""
        notes.append(f"showing {out['shown']} of {out['total']} entries{span} — name a day (on=) to read one")
    if out.get("before"):
        notes.append(f"{out['before']} more fall before today — name a day (on=) to read one")
    if out.get("unread"):
        notes.append(f"not a day: {out['unread']!r} (YYYY-MM-DD or A..B)")
    elif not out["lines"] and not out["candidates"]:
        notes.append("nothing found in: " + (", ".join(out["covers"]) or "no collection with times or people"))
    head = [f"(his entries with {out['with']} — every line below is with {out['with']})"] if out.get("with") and \
        out["lines"] else []  # a who read says whose its lines are: their text need not name her
    out["text"] = "\n".join(head + [x["line"] for x in out["lines"]] + [f"({n})" for n in notes])
    out["his"], out["ours"] = out["text"], ""
    return out

