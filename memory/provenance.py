"""Who vouches for a memory (INI-084, step 1): one vocabulary, four values, at two levels — a row's `meta.by` and an
edge's `by`. A row's `by` is who vouches for the row as a whole, never the provenance of each of its fields.

  · `said`    — HIS literal words, in a turn of his: the row keeps them (`meta.raw`, or the row's text IS them).
  · `door`    — what a door of ours executed or validated: a send that went out, an appointment saved, a piece's
                record entry, a task row the circuit closed, the dialogue we recorded.
  · `deduced` — what memory or the distiller inferred: a REM insight, a concept, an episode's summary, an interest the
                distiller drew from what he said.
  · `outside` — anything else: a worker, a widget's tick, a message he received, a quarantined turn, the open API.

Each write door ASSIGNS its value and the writer keeps it on the row, overwriting any `by` a caller put in `meta`.
A missing or unknown value is `outside`, the least power. `said` is only kept when the row carries his words and its
turn is trusted (`vouched`): asserting it is not enough. The one rule for «his word» (`retriever.channels.
his_word_sql`) reads this field; a new door declares its value and touches no rule.

Today `said` only SHOWS (the health line, the start cleanup); nothing AUTHORIZES on it. The gate for the first reader
that does: the opposite miss (an inferred atom the distiller marks `said`) measured on at least 100 inferred atoms,
ES and EN, written in that PR; and the door's rule that a distilled `said` alone is not enough — it asks him.
`tests/memory/unit/test_who_vouches_for_a_memory.py` pins the readers to today's.
"""
from __future__ import annotations

SAID, DOOR, DEDUCED, OUTSIDE = "said", "door", "deduced", "outside"
VALUES = (SAID, DOOR, DEDUCED, OUTSIDE)
#: The trust classes of a turn that is not his (a quarantined distillation, a peer's material).
_NOT_HIS = ("untrusted",)


def vouched(by: str | None, meta: dict) -> str:
    """The value the row keeps: `by` when it is known and earned, else the least power that holds."""
    by = by if by in VALUES else OUTSIDE
    if by == SAID and str(meta.get("trust") or "") in _NOT_HIS:
        return OUTSIDE
    if by == SAID and not str(meta.get("raw") or "").strip():
        return DEDUCED
    return by


def stamp(meta, by: str | None):
    """`meta` (dict, JSON or None) with `by` set by its door; a `by` the caller put there never survives."""
    import json
    if isinstance(meta, str):
        try:
            meta = json.loads(meta) if meta.strip() else {}
        except ValueError:
            meta = {"note": meta}
    meta = dict(meta) if isinstance(meta, dict) else {}
    meta.pop("by", None)
    return {**meta, "by": vouched(by, meta)}


def fill() -> dict:
    """Rows written before the field: filled ONCE from the stamps they already carry, then never again. Only the key
    is added (no date moves). An unknown stamp is `outside`. A distilled row cannot tell restated from inferred, so it
    is `deduced` unless its text IS his sentence (a net, the heuristic) or its sentence passes the writer's own
    critical-health test. Returns the count per value."""
    from . import db as _db
    from . import record_kinds
    entries = ", ".join(repr(k) for k in record_kinds.kinds()) or "''"
    m = "CASE WHEN json_valid(meta) THEN meta END"
    src = f"COALESCE(json_extract({m},'$.source'),'')"
    case = f"""CASE
        WHEN COALESCE(json_extract({m},'$.trust'),'') = 'untrusted' THEN '{OUTSIDE}'
        WHEN kind = 'msg' OR {src} LIKE 'worker:%' OR {src} = 'local' OR json_extract({m},'$.widget') IS NOT NULL
             THEN '{OUTSIDE}'
        WHEN kind IN ({entries}) OR kind IN ('conv', 'task') OR {src} IN ('task', 'conv')
             OR json_extract({m},'$.vault') IS NOT NULL THEN '{DOOR}'
        WHEN kind IN ('concept', 'insight', 'summary') OR {src} = 'rem' THEN '{DEDUCED}'
        WHEN {src} IN ('voice', 'typed') AND (json_extract({m},'$.path') LIKE '%-net'
             OR json_extract({m},'$.path') = 'heuristic') THEN '{SAID}'
        WHEN {src} IN ('voice', 'typed') THEN '{DEDUCED}'
        ELSE '{OUTSIDE}' END"""
    db = _db.get_db()
    rows = [dict(r) for r in db.query(f"SELECT id, {case} AS by, json_extract({m},'$.raw') AS raw FROM memories "
                                      f"WHERE {m} IS NULL OR json_extract({m},'$.by') IS NULL")]
    from .writer.policy import _is_critical_health
    for r in rows:   # a distilled row: his only when its sentence is what the writer holds as his critical health
        if r["by"] == DEDUCED and r["raw"] and _is_critical_health(r["raw"]):
            r["by"] = SAID
    for r in rows:
        db.execute("UPDATE memories SET meta=json_set(CASE WHEN json_valid(meta) THEN meta ELSE '{}' END,'$.by',?) "
                   "WHERE id=?", (r["by"], r["id"]))
    out = {v: 0 for v in VALUES}
    for r in rows:
        out[r["by"]] += 1
    return out
