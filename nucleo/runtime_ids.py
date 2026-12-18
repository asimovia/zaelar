"""nucleo/runtime_ids.py — the ONE owner of identity: the process's (boot stamp, named counters) and every object's.

  · `boot_id()` — a short random stamp for this run, rolled whenever a counter is rewound (`reset_seq`). Compose it
    into any id that must not collide with a previous run's (`sheets.sheet_id_for` → `f"{boot_id()}-{task_id}"`).
  · `next_seq(name)` — a named, thread-safe, monotonic counter, per process by design: a counter born elsewhere
    as a module-level `_seq` is red in the architecture ratchet (`test_process_identity_has_ONE_owner`);
    `request_token()` is a control token (one request, job or walk) and `process_token()` this process's, 128 random
    bits each: a token that may be stored must never repeat after a restart, which a short stamp and a counter do.
  · `new_id(prefix)` / `kind_of(id)` — the one mint of an object id and the kind it names (T-conv-design-review
    §18, §20). Each owner registers its prefixes once (`ID_PREFIXES`) and its pre-standard forms as they are
    (any other key); node 7.231 holds a prefix to one owner and counts the mints made outside this door.
"""
from __future__ import annotations

import secrets
import threading
import time

_BOOT = secrets.token_hex(3)
_PROCESS = secrets.token_hex(16)
_IMPORTED_AT = time.time()
_BOOT_WALL: float | None = None
_lock = threading.Lock()
_seqs: dict[str, int] = {}


def boot_id() -> str:
    """This process's stamp. Stable for the whole process lifetime, different every restart."""
    return _BOOT


def boot_wall() -> float:
    """When this PROCESS started, wall clock (V2-871): the OS's own record of the process, so the boot is the
    process's and not this module's import. Read once; this module's import time if the OS cannot say."""
    global _BOOT_WALL
    if _BOOT_WALL is None:
        try:
            import psutil
            _BOOT_WALL = float(psutil.Process().create_time())
        except Exception as e:  # noqa: BLE001 — the import time is a later, still honest, boot
            _BOOT_WALL = _IMPORTED_AT
            import logging
            logging.getLogger(__name__).debug("runtime_ids: process start unreadable (%r), import time used", e)
    return _BOOT_WALL


def next_seq(name: str) -> int:
    """The next value of the named counter, starting at 1. Thread-safe; per-process (see module docstring)."""
    with _lock:
        _seqs[name] = _seqs.get(name, 0) + 1
        return _seqs[name]


def reset_seq(name: str) -> None:
    """Restart one named counter AND roll the boot stamp with it. A rewind is not test-only: the operator's reset
    (`nucleo/reset.py::reset_all`) calls it, and with the old stamp every errand of the next session got the same
    sheet as the previous one's first errand. Rolling the stamp keeps every id composed with `boot_id()` unique
    across a rewind by construction; sheets from before the reset belong to the session it forgot."""
    global _BOOT
    with _lock:
        _seqs.pop(name, None)
        _BOOT = secrets.token_hex(3)


def errand_key(rec_or_id) -> str:
    """THE key of anything stored per errand (V2-868): the durable row id when the errand has one, else the
    boot-stamped task id (the same composition as `ledger.task_uid` and `sheets.sheet_id_for`); a bare counter
    repeats across restarts. Accepts a record (`uid`, `task_id`) or an id; "" when there is nothing to key on."""
    if rec_or_id is None:
        return ""
    if isinstance(rec_or_id, (str, int)):
        uid, tid = "", str(rec_or_id).strip()
    else:
        uid = str(getattr(rec_or_id, "uid", "") or "").strip()
        tid = str(getattr(rec_or_id, "task_id", "") or "").strip()
    if uid:
        return uid
    if not tid:
        return ""
    return f"{boot_id()}-{tid}" if tid.isdigit() else tid


def request_token() -> str:
    """A CONTROL token (§20.3: one request's correlation, compared by equality; a stored object gets `new_id`)."""
    return secrets.token_hex(16)


def process_token() -> str:
    """This process's token: stable for its lifetime, never the same in another (a state stamped with it is stale)."""
    return _PROCESS


#: The 8 characters after an id's prefix: lowercase and digits with no look-alikes (no 0/o, 1/l/i).
ID_ALPHABET = "23456789abcdefghjkmnpqrstuvwxyz"


def new_id(prefix: str, taken=()) -> str:
    """THE mint of every object id (§18.1, §20): `<prefix>_<8 of ID_ALPHABET>`, its prefix registered once; its owner's
    store refuses a duplicate at insert and mints again; plumbing ids keep their legacy form (§20.7)."""
    if not prefix or kind_of(f"{prefix}_{'a' * 8}") != prefix:
        raise ValueError(f"an id prefix is three lowercase letters, not {prefix!r}")
    while (got := f"{prefix}_{''.join(secrets.choice(ID_ALPHABET) for _ in range(8))}") in taken:
        pass                                            # its owner's store holds it already: mint again
    return got


def kind_of(oid) -> str:
    """The kind an id from `new_id` names, or "" for anything else (a title, a number, «#n», a legacy id)."""
    head, _sep, tail = str(oid or "").partition("_")
    return head if len(tail) == 8 and set(tail) <= set(ID_ALPHABET) and len(head) == 3 and head.isalpha() \
        and head.islower() and head.isascii() else ""


_KINDS: dict[str, str] = {}


def owners() -> list[str]:
    """The modules that register object kinds: declared data (`id_owners.json`), proven equal to the tree by its ratchet."""
    import json, pathlib
    return json.loads((pathlib.Path(__file__).with_name("id_owners.json")).read_text(encoding="utf-8"))["owners"]


def registered() -> dict[str, str]:
    """Every standard prefix → its owner, from the declarations as loaded (the `ID_PREFIXES` of the owners declared in
    `id_owners.json`, the manifests' `collections.<c>.prefix` through `widgets.runtime`), once; only a door refusing
    an id no row of its own asks (§22)."""
    if not _KINDS:
        import importlib
        from widgets import runtime
        for mod in owners():
            decl = getattr(importlib.import_module(mod), "ID_PREFIXES", {})
            _KINDS.update({k: mod for k in decl if kind_of(f"{k}_{'a' * 8}") == k})
        for wid in (c.get("id") for c in runtime.catalog()):
            cols = (runtime.get(wid) or {}).get("collections") or {}
            _KINDS.update({c["prefix"]: f"{wid}.{n}" for n, c in cols.items() if isinstance(c, dict) and c.get("prefix")})
    return _KINDS
