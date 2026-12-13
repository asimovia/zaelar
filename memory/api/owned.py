"""The owner stamp of a fact a piece keeps (V2-967-T5), for the one-shot backfill of pills written before it existed.

`ownerless` lists the facts that could be owned and carry no stamp; `stamp_owners` sets `meta.owner` on them (and
`stamp_written` on the row a live write just landed) and touches nothing else (text, kind, validity stay); `unstamp_owners` removes the stamp again — the backfill is reversible.
"""
from __future__ import annotations

import json

from .. import db as _db
from .. import record_kinds as _rk
from ..history import UNOWNED_KINDS


def ownerless(limit: int = 500, after_id: int = 0) -> list[dict]:
    """[{id, text, kind, task_id}] — valid facts with no `meta.owner`, not an entry, oldest id first after `after_id`."""
    rows = _db.get_db().query(
        f"SELECT id, text, kind, meta FROM memories WHERE valid=1 AND id > ? AND kind NOT IN "
        f"({', '.join(repr(k) for k in UNOWNED_KINDS)}) AND {_rk.not_entry_sql()} AND json_extract(meta,'$.owner') IS NULL "
        "AND (json_extract(meta,'$.trust') IS NULL OR json_extract(meta,'$.trust') != 'untrusted') "
        "ORDER BY id LIMIT ?", (int(after_id), int(limit)))
    out = []
    for r in rows:
        try:
            m = json.loads(r["meta"] or "{}") or {}
        except (TypeError, ValueError):
            m = {}
        out.append({"id": int(r["id"]), "text": r["text"] or "", "kind": r["kind"] or "",
                    "task_id": str((m if isinstance(m, dict) else {}).get("task_id") or "")})
    return out


def stamp_owners(pairs: dict[int, str]) -> int:
    """Set `meta.owner` on each id (only a registered owner); the count stamped."""
    held, db, n = set(_rk.owners().values()), _db.get_db(), 0
    for mid, owner in (pairs or {}).items():
        if owner in held:
            db.execute("UPDATE memories SET meta=json_set(CASE WHEN json_valid(meta) THEN meta ELSE '{}' END,"
                       "'$.owner',?) WHERE id=?", (owner, int(mid)))
            n += 1
    return n


def stamp_written(text: str, turn: str, owner: str) -> int:
    """Stamp `owner` on the valid row a write just landed (its exact text, from that dialogue turn); the count."""
    if owner not in set(_rk.owners().values()):
        return 0
    db = _db.get_db()
    rows = db.query("SELECT id FROM memories WHERE valid=1 AND text=? AND COALESCE(json_extract(meta,'$.turn'),'')=? "
                    "AND json_extract(meta,'$.owner') IS NULL", (str(text), str(turn or "")))
    return stamp_owners({int(r["id"]): owner for r in rows})


def unstamp_owners(ids) -> int:
    """Remove `meta.owner` from the given ids (the ones a backfill stamped); the count cleared."""
    db, want = _db.get_db(), [int(i) for i in ids or ()]
    for mid in want:
        db.execute("UPDATE memories SET meta=json_remove(meta,'$.owner') WHERE id=?", (mid,))
    return len(want)
