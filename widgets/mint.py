"""A collection's own ids, minted by the store (INI-084 step 1).

A collection declares `mint.same` beside its `id`: a field or list of fields identifying a mirrored
row. Carry an id only for a complete key unique on both sides. A row with an id keeps it unchanged.

`fill` runs on every save (`store.save`); `backfill` brings a store written before the declaration up to date once,
at the engine's start, so the record sync finds an id on every row.
"""
from __future__ import annotations

import json
import os
import uuid
from collections import Counter

from loguru import logger


def _minted(widget_id: str) -> list[tuple[str, str, tuple[str, ...]]]:
    """(collection, id field, carry fields) of every collection of `widget_id` that mints its ids."""
    from widgets import runtime
    colls = (runtime.get(str(widget_id).split("::", 1)[0].split("--", 1)[0]) or {}).get("collections")
    out = []
    for coll, spec in (colls if isinstance(colls, dict) else {}).items():
        mint = spec.get("mint") if isinstance(spec, dict) else None
        if isinstance(mint, dict) and spec.get("id"):
            same = mint.get("same") or []
            fields = [same] if isinstance(same, str) else same
            if not isinstance(fields, list) or not all(isinstance(f, str) and f for f in fields):
                fields = []
            out.append((str(coll), str(spec["id"]), tuple(fields)))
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


def _key(row: dict, fields: tuple[str, ...]) -> tuple:
    return tuple(str(row[f]) for f in fields) if fields and all(row.get(f) for f in fields) else ()


def fill(widget_id: str, data: dict) -> int:
    """Give every row of a minting collection of `data` its id (in place); returns how many were minted."""
    minted, before = 0, None
    for coll, idf, same in _minted(widget_id):
        rows = data.get(coll) if isinstance(data, dict) else None
        missing = [r for r in rows if isinstance(r, dict) and not r.get(idf)] if isinstance(rows, list) else []
        if not missing:
            continue
        before = _before(widget_id) if before is None else before
        carry = {}
        for old in before.get(coll) or []:
            if isinstance(old, dict) and (key := _key(old, same)):
                carry[key] = old.get(idf) if key not in carry else None
        counts = Counter(_key(r, same) for r in rows if isinstance(r, dict))
        taken = {str(r.get(idf)) for r in rows if isinstance(r, dict) and r.get(idf)}
        for r in missing:
            key = _key(r, same)
            got = carry.get(key) if counts[key] == 1 else None
            r[idf] = str(got) if got and str(got) not in taken else uuid.uuid4().hex[:12]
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
