"""nucleo/circuit/baseline.py — what an end state remembers at BIRTH, so a state already true then proves nothing.

Two clauses of `verify.py`'s grammar are judged against the moment the request was born, not against the product
alone:

  · `expect: changed` (a scalar) — the value it WAS («set it as my background» when the phrase names an index, not a
    title): `baseline`;
  · `expect: added` (rows, V2-847) — the rows that ALREADY matched: `baseline_ids`. A send's end state is a NEW
    message in what left, not one like it from last week. Measured in a live session (2026-11-04): «tell her I'm on my
    way» could be «met» by an older identical message, and by a row still sitting in the queue.

A row without an id cannot be told new from old, so an `added` clause over it reads unverifiable (None), never met.
`spec.py` writes the baselines when the end state is rendered or born; `verify.check_clause` reads them.
"""
from __future__ import annotations

from loguru import logger


def snapshot(done_when) -> None:
    """Write each clause's baseline, once (a clause that already carries one keeps it)."""
    from nucleo.circuit import verify as _verify
    _mode, clauses = _verify._clauses(done_when)
    from nucleo.circuit import reported as _reported
    for c in clauses:
        if _reported.field_of(c) and (dev := _reported.device(c)):
            c["dev"] = dev
        expect = str(c.get("expect") or "").lower()
        if expect == "changed" and "baseline" not in c:
            c["baseline"] = _reported.baseline(c) if _reported.field_of(c) else _verify.current_value(c)
        elif expect == "added" and "baseline_ids" not in c:
            ids = row_ids(c)
            if ids is not None:
                c["baseline_ids"] = ids


def stated_values(clause: dict) -> set[str]:
    """The values a row must carry, regardless of the keys the worker used for them."""
    from widgets import rows
    return {rows._fold(v) for v in (clause.get("with") or {}).values() if str(v).strip()}


def hits(clause: dict, wid: str, coll: str) -> list[dict] | None:
    """The rows of `coll` the clause's `where` and `with` select — and, with `acted` (a field the card reports, holding
    the row's id: `report.playing_id`), only the row it reports it acts on, so a pick's condition is checked on the row
    that plays, never on «some row meets it» (INI-090 S5). None when that field cannot be read."""
    from widgets import rows
    matched = rows.select(wid, coll, clause.get("where") if isinstance(clause.get("where"), dict) else {})
    stated = stated_values(clause)
    found = [r for r in matched if all(v in rows._fold(r) for v in stated)]   # T-19 R2: a bare row is not it
    if not clause.get("acted"):
        return found
    from nucleo.circuit import verify
    cur = verify.current_value({"widget": wid, "field": str(clause["acted"])})
    if cur in (None, ""):
        return None
    idf = str(rows.spec(wid, coll).get("id") or "id")
    return [r for r in found if rows._fold(r.get(idf)) == rows._fold(cur)]


def left(clause: dict) -> dict:
    """The rows a clause that wants NONE still finds, by their label ({"rows": [...]}, at most 8) — what is left, by
    name: a built widget's criteria not met yet (INI-083 D6) reach the row's ending as themselves, not as a count."""
    try:
        from widgets import rows
        wid, coll = str(clause.get("widget") or "").strip().lower(), str(clause.get("collection") or "").strip()
        if clause.get("expect") != "absent" or not coll or coll not in rows.declared(wid):
            return {}
        label = str(rows.spec(wid, coll).get("label") or "id")
        named = [str(r.get(label) or r.get("id") or "") for r in hits(clause, wid, coll)][:8]
        return {"rows": named} if named else {}
    except Exception as e:  # noqa: BLE001 — what is left unread is simply not named
        __import__("loguru").logger.debug(f"baseline: rows left unread ({e!r})")
        return {}


def _id_field(clause: dict) -> str:
    """The id field the clause's collection DECLARES (`contactos.groups` keys on `groupId`), `id` by default."""
    try:
        from widgets import rows
        wid = str(clause.get("widget") or "").strip().lower()
        coll = str(clause.get("collection") or "").strip()
        return str(rows.spec(wid, coll).get("id") or "id") if wid and coll else "id"
    except Exception:  # noqa: BLE001
        return "id"


def _ids(found: list[dict], id_field: str = "id") -> list[str] | None:
    """The rows' ids, or None when one has none — a row that cannot be named cannot be told new from old.
    The collection's declared id field is read first; a bare `id` still names a row that carries only that."""
    ids = [str(r.get(id_field) or r.get("id") or "").strip() for r in found]
    return None if any(not i for i in ids) else ids


def added(clause: dict, found: list[dict]) -> bool | None:
    """Is one of the rows the clause selects NEW since birth? None with nothing to compare against."""
    base = clause.get("baseline_ids")
    ids = _ids(found, _id_field(clause))
    if not isinstance(base, list) or ids is None:
        return None
    return any(i not in base for i in ids)


def row_ids(clause: dict) -> list[str] | None:
    """The ids of the rows a row clause selects NOW — the baseline of an `added` clause. None when unreadable."""
    try:
        from nucleo.circuit import verify as _verify
        from widgets import rows
        if _verify.kind_of(clause) != "rows":
            return None
        wid = str(clause.get("widget") or "").strip().lower()      # the instance: its rows live there (a sheet)
        coll = str(clause.get("collection") or "").strip()
        if not wid or coll not in rows.declared(wid):
            return None
        return _ids(hits(clause, wid, coll), _id_field(clause))
    except Exception as e:  # noqa: BLE001
        logger.debug(f"baseline: unreadable ({e!r})")
        return None
