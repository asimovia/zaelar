"""A collection's own ids, minted by the store (INI-084 step 1).

A collection declares `"mint": {"same": "<field>"}` beside its `id`: every row it saves without an id gets one, once,
and keeps it — never a title, which he can change. `same` names the field a mirror re-imports a row by (a calendar's
event id): a row that comes back without our id takes the id of the row that had that field, so importing twice
neither duplicates an identity nor changes it. Idempotent: a row that has its id is never touched.

`fill` runs on every save (`store.save`); `backfill` brings a store written before the declaration up to date once,
at the engine's start, so the record sync finds an id on every row.
"""
from __future__ import annotations

import json
import os
import uuid

from loguru import logger


def _minted(widget_id: str) -> list[tuple[str, str, str]]:
    """(collection, id field, carry field) of every collection of `widget_id` that mints its ids."""
    from widgets import runtime
    colls = (runtime.get(str(widget_id).split("::", 1)[0].split("--", 1)[0]) or {}).get("collections")
    out = []
    for coll, spec in (colls if isinstance(colls, dict) else {}).items():
        mint = spec.get("mint") if isinstance(spec, dict) else None
        if isinstance(mint, dict) and spec.get("id"):
            out.append((str(coll), str(spec["id"]), str(mint.get("same") or "")))
    return out


def _before(widget_id: str) -> dict:
    from widgets import store
    path = store._path(widget_id)
    if not os.path.exists(path):
        return {}                                    # its first save: no id to carry
    try:
        with open(path, encoding="utf-8") as f:
            got = json.load(f)
    except (OSError, ValueError) as e:
        logger.warning(f"mint: {widget_id} — its saved store is unreadable, ids not carried ({e!r})")
        got = {}
    return got if isinstance(got, dict) else {}


def fill(widget_id: str, data: dict) -> int:
    """Give every row of a minting collection of `data` its id (in place); returns how many were minted."""
    minted, before = 0, None
    for coll, idf, same in _minted(widget_id):
        rows = data.get(coll) if isinstance(data, dict) else None
        missing = [r for r in rows if isinstance(r, dict) and not r.get(idf)] if isinstance(rows, list) else []
        if not missing:
            continue
        before = _before(widget_id) if before is None else before
        carry = {str(r[same]): str(r[idf]) for r in before.get(coll) or [] if isinstance(r, dict)
                 and same and r.get(same) and r.get(idf)}
        taken = {str(r.get(idf)) for r in rows if isinstance(r, dict) and r.get(idf)}
        for r in missing:
            got = carry.get(str(r.get(same) or "")) if same else None
            r[idf] = got if got and got not in taken else uuid.uuid4().hex[:12]
            taken.add(r[idf])
            minted += 1
    return minted


def backfill() -> int:
    """Every minting store written before its declaration, filled and saved once; returns the rows minted."""
    from widgets import runtime, store
    total = 0
    for w in runtime.catalog():
        wid = str(w.get("id") or "")
        if not (wid and _minted(wid) and os.path.exists(store._path(wid))):
            continue
        with store.mutating(wid):
            data = _before(wid)
            n = fill(wid, data)
            if n:
                store.save(wid, data)
                logger.info(f"mint: {wid} — {n} rows got their own id")
            total += n
    return total
