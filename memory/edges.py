"""The graph's edges: which types a reader walks, a record's relations, and edges that follow their row (INI-084).

  · An edge TYPE is declared once by its owner (`declare`). The graph channel and PPR walk only the types declared
    `walk=True`; a type nobody declared is kept and read by its own reader, never walked — a person with 300
    appointments must not drag every recall through her node. The writer declares `about` (pill ↔ concept); a
    record's people declare their type with `walk=False`, read by `recall(who=)`.
  · Each edge says who vouches for it (`by`, the vocabulary of `memory.provenance`; unknown → `outside`).
  · A record's relations are REPLACED on every sync (`relate`): a person taken off loses her edge on that save.
  · A row superseded through its slot hands its edges to the row that replaces it, both ways (`carry`): a relation is
    tied to the identity, never to a row id.
"""
from __future__ import annotations

import threading

from . import provenance

_walk: dict[str, bool] = {}
_lock = threading.Lock()


def declare(type_: str, *, walk: bool) -> None:
    """`type_` is an edge type its owner declares; `walk` says whether the graph's readers walk it."""
    with _lock:
        _walk[str(type_)] = bool(walk)


def walked() -> tuple[str, ...]:
    """The types the graph walks, in a stable order."""
    with _lock:
        return tuple(sorted(t for t, w in _walk.items() if w))


def walked_sql() -> tuple[str, tuple]:
    """(`type IN (…)` clause, its params) for a walker; nothing declared walks nothing."""
    types = walked()
    return (f"type IN ({','.join('?' * len(types))})", types) if types else ("0", ())


def relate(db, from_id: int, type_: str, targets: list[tuple[int, str]]) -> None:
    """The `type_` edges of `from_id` become exactly `targets` ((to_id, by), the strongest `by` once per target)."""
    rank = {v: i for i, v in enumerate(provenance.VALUES)}
    best: dict[int, str] = {}
    for to_id, by in targets:
        by = by if by in rank else provenance.OUTSIDE
        if int(to_id) not in best or rank[by] < rank[best[int(to_id)]]:
            best[int(to_id)] = by
    with db.cursor() as cur:
        cur.execute("DELETE FROM edges WHERE from_id=? AND type=?", (int(from_id), str(type_)))
        cur.executemany('INSERT OR REPLACE INTO edges (from_id, to_id, type, weight, "by") VALUES (?,?,?,1.0,?)',
                        [(int(from_id), t, str(type_), b) for t, b in best.items() if t != int(from_id)])


def carry(cur, old_ids: list[int], new_id: int) -> None:
    """The edges of `old_ids` (superseded) now hang on `new_id`, both ends; a duplicate of one it has is dropped."""
    if not old_ids:
        return
    ph = ",".join("?" * len(old_ids))
    for col in ("from_id", "to_id"):
        cur.execute(f"UPDATE OR IGNORE edges SET {col}=? WHERE {col} IN ({ph})", (int(new_id), *old_ids))
        cur.execute(f"DELETE FROM edges WHERE {col} IN ({ph})", tuple(old_ids))
    cur.execute("DELETE FROM edges WHERE from_id=to_id AND from_id=?", (int(new_id),))
