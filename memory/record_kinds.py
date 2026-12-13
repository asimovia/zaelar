"""The kinds of ENTRY a piece keeps in memory: one row per record it holds, `slot = <kind>:<record id>` (INI-084).

A piece declares its records once (`collections.<c>.record` in its manifest); the record sync registers each
declared kind here, and memory reads this registry wherever an entry differs from his own memory:

  · no vector — an entry is read by its words, in its own lane (one embedding per record would be paid for nothing);
  · out of the `own` lane, so `all` too — thousands of entries would win every own recall by volume; each kind is
    read in its lane, `record:<kind>`, by the caller that asks about those records;
  · out of the memory viewer's counts of his own memory;
  · read FRESH: a read of the lane `record:<kind>` first runs the refresh its writer set (`on_read`), so a piece's save
    only marks it pending and the reader of its entries is the one who waits for them.

The registry is kept in the database it describes (`kv`, `record.kinds`), so a process that reads before any piece
has synced still keeps the entries out of his recall.

A kind is refused when it carries `:` or a space, when another collection already declared it, or when rows that are
not its entries already use it (as their kind, or as the prefix of their slot): two owners never share a namespace.
"""
from __future__ import annotations

import re
import threading

#: The prefix of a kind's lane name: `record:<kind>`.
LANE_PREFIX = "record:"
_KIND = re.compile(r"^[a-z][a-z0-9_]{1,31}$")
#: The importance every entry is written with: a piece's record, below his own facts.
IMPORTANCE = 0.4
#: The kv key the registry is kept under, in the database its entries live in.
KV_KEY = "record.kinds"
_owners: dict[str, str] = {}
_kept: dict[str, dict] = {}      # database path → its registry as kept there (read once)
_lock = threading.Lock()
_refresh = None                  # the entries' writer: brings a kind's pending entries up to date before a read
_reading = threading.local()


def _stored() -> dict:
    from .db import db_path
    from .kv_store import kv_get
    key = str(db_path())
    if key not in _kept:
        got = kv_get(KV_KEY, {})
        _kept[key] = dict(got) if isinstance(got, dict) else {}
    return _kept[key]


def _keep(kind: str, owner: str) -> None:
    from .kv_store import kv_set
    held = _stored()
    if held.get(kind) != owner:
        held[kind] = owner
        kv_set(KV_KEY, held)


def register(kind: str, owner: str) -> str:
    """Register `kind` for `owner` (`<widget>.<collection>`): '' when it is (or already was) its kind, else why not."""
    k = str(kind or "").strip()
    if not _KIND.match(k):
        return f"kind «{k}» must be one lowercase word (no `:`, no space)"
    with _lock:
        held = {**_stored(), **_owners}
        if held.get(k, owner) != owner:
            return f"kind «{k}» is already declared by {held[k]}"
        if k not in held and _used_by_others(k):
            return f"kind «{k}» is already used by rows that are not its entries"
        _owners[k] = owner
        _keep(k, owner)
    return ""


def _used_by_others(kind: str) -> bool:
    from .db import get_db
    esc = kind.replace("_", "\\_")
    rows = get_db().query("SELECT 1 FROM memories WHERE (kind = ? OR slot LIKE ? ESCAPE '\\') "
                          "AND NOT (kind = ? AND slot LIKE ? ESCAPE '\\') LIMIT 1",
                          (kind, f"{esc}:%", kind, f"{esc}:%"))
    return bool(rows)


def kinds() -> tuple[str, ...]:
    return tuple(sorted({*_owners, *_stored()}))


def owners() -> dict[str, str]:
    """{kind: `<widget>.<collection>`} for every registered kind: who owns the facts of that kind (V2-967-T5)."""
    return {**_stored(), **_owners}


def is_entry(kind: str) -> bool:
    return str(kind or "") in kinds()


def not_entry_sql(col: str = "kind") -> str:
    """The SQL condition that keeps out every entry kind (`1=1` while none is registered)."""
    ks = kinds()
    return f"{col} NOT IN ({', '.join(repr(k) for k in ks)})" if ks else "1=1"


def lane_kind(lane: str) -> str:
    """The kind a `record:<kind>` lane reads, or ''."""
    k = str(lane or "").removeprefix(LANE_PREFIX) if str(lane or "").startswith(LANE_PREFIX) else ""
    return k if _KIND.match(k) else ""


def on_read(fn) -> None:
    """Set the refresh a read of a record lane runs first (`fn(kind)`); one writer of entries, so one refresh."""
    global _refresh
    _refresh = fn


def fresh(lane: str) -> None:
    """Before `lane` is read: when it is a record lane, its kind's pending entries are written. A failed refresh
    leaves the read on the entries as they are (never blocks it); a refresh never re-enters itself."""
    kind = lane_kind(lane)
    if not (kind and _refresh) or getattr(_reading, "on", False):
        return
    _reading.on = True
    try:
        _refresh(kind)
    except Exception as e:  # noqa: BLE001
        from loguru import logger
        logger.debug(f"record_kinds: refresh of {kind} failed ({e!r}); read as it is")
    finally:
        _reading.on = False


def forget() -> None:
    """Tests: an empty registry."""
    with _lock:
        _owners.clear()
        _kept.clear()
