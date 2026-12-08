"""Every record a piece keeps has ONE entry in his memory (INI-084 step 1).

A piece declares it once, on a collection of its manifest:

    "books":    {"id": "bookId", "record": {"kind": "book", "text": ["title", "author"]}}
    "contacts": {"id": "contactId", "record": {"kind": "contact", "by": "record", "hidden": "hidden"}}

`kind` names the entry: its identity is the slot `<kind>:<record id>`, never a row id (a changed record supersedes
its line in the same slot). By default the line is the named `text` fields, in order. The exception, `by`, names a
module INSIDE the declaring widget's own folder whose `entries(rows)` hands back `[{id, text, meta}]`, closest first —
for a line the fields alone do not make. `hidden` names a field that keeps a row out. Whatever writes it, the line
goes through the same floor: no phone number and no address in text a model reads. A piece that does not answer
keeps its entries as they were: silence is never read as «every row is gone». A record that declares `"lasts": true`
is something that HAPPENED (a send): its row leaving the piece's window does not undo it, so its entry is kept as
last written.

The kind is registered with memory (`memory.register_record_kind`): one owner per kind, read by its words in its own
lane (`record:<kind>`), no vector, never in his recall. A SAVE only marks it pending, per PROCESS (O(1); another
process reads the entries as the engine left them); a READ of the lane writes them first, DIRECTLY (no vector to
queue for, and that read must find them), as do REM and the engine's start (a base never synced is all pending).
"""
from __future__ import annotations

import re
import threading

from loguru import logger

from . import record_relations as _rel

#: Entries written per pass: a large first index is spread over passes instead of flooding the write queue.
SYNC_BATCH = 300
#: How long the pass waits for a piece's own `entries`.
_WAIT_S = 8.0
#: Passes the start drain runs at most (SYNC_BATCH each).
_DRAIN_PASSES = 200
#: An address, or a number long enough to be a phone — not the digits glued to a word (a record id such as `c123456`),
#: nor a calendar day (YYYY-MM-DD), which is no one's number.
_REDACT = re.compile(r"\S+@\S+|(?<![\w:])(?!\d{4}-\d\d-\d\d(?!\d))\+?\d[\d\s().-]{4,}\d")
#: The declarations refused, and why (said once each).
refused: dict[str, str] = {}
#: The widgets this PROCESS saved since their entries were last brought up to date (not shared between processes).
_pending: set[str] = set()
_plock = threading.Lock()


def floor(s) -> str:
    """A text as it may reach a line a model reads: no phone number, no address."""
    return re.sub(r"\s+", " ", _REDACT.sub("", str(s or ""))).strip(" ,;·-")


def _refuse(owner: str, why: str) -> None:
    if owner not in refused:
        refused[owner] = why
        logger.warning(f"records: {owner} declares a record that is refused — {why}")


def declared_with_ids(only: str = "") -> list[tuple[str, str, dict, str]]:
    """(widget id, collection, its `record`, its declared id field) for every collection that declares one."""
    from widgets import rows
    return [(w, c, rec, str(rows.spec(w, c).get("id") or "id")) for w, c, rec in _declared(only)]


def _declared(only: str = "") -> list[tuple[str, str, dict]]:
    """(widget id, collection, its `record`) for every collection that declares one, its kind registered."""
    from memory import api as memory
    from widgets import runtime
    out = []
    for w in runtime.catalog():
        wid = str(w.get("id") or "")
        colls = w.get("collections") if isinstance(w.get("collections"), dict) else {}
        for coll, spec in colls.items():
            rec = spec.get("record") if isinstance(spec, dict) else None
            if not (wid and isinstance(rec, dict)) or (only and wid != only):
                continue
            owner, by = f"{wid}.{coll}", str(rec.get("by") or "")
            why = ("`by` names a module of its own folder" if by and not by.isidentifier()
                   else memory.register_record_kind(str(rec.get("kind") or ""), owner))
            if why:
                _refuse(owner, why)
                continue
            _rel.declare(rec)                            # its entries' time and people, when it declares them
            out.append((wid, str(coll), rec))
    return out


def _from_fields(rows: list[dict], rec: dict, idf: str = "id") -> list[dict]:
    out = []
    for r in rows:
        words = [str(r.get(f) or "").strip() for f in rec.get("text") or []]
        rid = str(r.get(idf) or r.get("id") or "").strip()
        if rid and any(words):
            out.append({"id": rid, "text": " · ".join(w for w in words if w), "meta": {}, "row": r})
    return out


def _entries(wid: str, coll: str, rec: dict) -> list[dict] | None:
    """The collection's entries, or None when its rows could not be read or its piece did not answer (then nothing of
    that kind is invalidated: an unread store is not an emptied one)."""
    from widgets import hooks, rows
    if rows.held(wid, coll) is None:
        logger.warning(f"records: {wid}.{coll} could not be read; its entries are kept as they are")
        return None
    hide = str(rec.get("hidden") or "")
    got = [r for r in rows.select(wid, coll, None) if not (hide and r.get(hide))]
    idf = str(rows.spec(wid, coll).get("id") or "id")
    if not rec.get("by"):
        return _from_fields(got, rec, idf)
    out = hooks.call(wid, "entries", got, wait=_WAIT_S, module=str(rec["by"]))
    if out is hooks.NONE:
        logger.warning(f"records: {wid}.{coll} declares `by: {rec['by']}` and its `entries` did not answer")
        return None
    return [e for e in out or [] if isinstance(e, dict) and e.get("id") and e.get("text")]


def sync(widget: str = "", limit: int = SYNC_BATCH) -> dict:
    """One bounded pass over the declared records (of `widget`, or all): `{written, removed, pending}`; `pending` > 0
    means the next pass carries on. Only lines that changed are written; a record that is gone has its entry
    invalidated (kept, never deleted)."""
    from memory import api as memory
    want: dict[str, dict] = {}
    kinds, silent = set(), set()
    for wid, coll, rec in _declared(widget):
        kind, got = str(rec["kind"]), _entries(wid, coll, rec)
        # an unanswered piece keeps what it had (silence ≠ «all gone»); so does one whose records LAST
        (silent if got is None or rec.get("lasts") is True else kinds).add(kind)
        placing = bool(rec.get("time") or rec.get("people"))
        for e in got or []:
            text = floor(e["text"])
            if text:
                at = _rel.placed(e["row"], rec) if placing and isinstance(e.get("row"), dict) else None
                want.setdefault(f"{kind}:{e['id']}", {"text": text, "kind": kind, "at": at,
                                                      "meta": {**(e.get("meta") or {}), "record": f"{wid}.{coll}"}})
    have = {r["slot"]: r for k in kinds | silent for r in memory.by_slot_prefix(f"{k}:", limit=100_000)}
    removed = sum(memory.clear_slot(s) for s in have if s not in want and s.split(":", 1)[0] not in silent)
    todo = [(slot, e) for slot, e in want.items() if (have[slot]["text"] if slot in have else None) != e["text"]
            or (e["at"] and have[slot]["sig"] != e["at"]["sig"])]
    # the people an entry names go before the entries that name them: a batch of entries waiting on a person never
    # starves the person out of the pass (a stable sort, so the order within each part is kept)
    todo = sorted(todo, key=lambda se: bool(se[1]["at"] and se[1]["at"].get("relations")))[:limit]
    ids = {}
    for slot, e in todo:     # every line first, then their places: a person written in this pass is found
        ids[slot] = (have[slot]["id"] if slot in have and have[slot]["text"] == e["text"] else
                     memory.write_now(e["text"], kind=e["kind"], level="long", slot=slot, meta=e["meta"], by="door"))
    # an entry whose people have no entry yet (another piece's, not synced) is placed again by a later pass: pending
    waiting = sum(1 for slot, e in todo if e["at"] and memory.place_entry(int(ids[slot]), **e["at"]))
    pending = sum(1 for slot, e in want.items() if (have[slot]["text"] if slot in have else None) != e["text"]
                  or (e["at"] and have[slot]["sig"] != e["at"]["sig"])) - len(todo)
    return {"written": len(todo), "removed": removed, "pending": max(0, pending) + waiting}


def touched(widget: str) -> None:
    """The store saved `widget`: its entries are now pending (O(1); the next read of their lane writes them)."""
    with _plock:
        _pending.add(str(widget or ""))


def fresh(kind: str) -> None:
    """A read of `record:<kind>` is about to run: the pending widgets that declare `kind` are synced first. A widget a
    bounded pass did not finish stays pending."""
    with _plock:
        todo = sorted(_pending)
    for wid in todo:
        if kind not in {str(rec.get("kind") or "") for _w, _c, rec in _declared(wid)}:
            continue
        with _plock:
            _pending.discard(wid)
        if sync(wid)["pending"]:
            touched(wid)


def _everything() -> dict:
    """One pass over every declared record (REM's phase); a pass that leaves nothing pending clears the marks."""
    with _plock:
        marked = set(_pending)
    got = sync()
    if not got["pending"]:
        with _plock:
            _pending.difference_update(marked)
    return got


def drain() -> dict:
    """Every pending entry, now (the engine's start: a base that was never synced is fully pending), and no entry
    left carrying the health stamp the writer once gave a row that is not his word."""
    total = {"written": 0, "removed": 0, "pending": 0}
    try:
        from widgets import mint
        mint.backfill()            # a store written before its collection minted ids gets them once, before the sync
    except Exception as e:  # noqa: BLE001 — rows without an id keep no entry until their next save
        logger.warning(f"records: id backfill failed ({e!r})")
    for _ in range(_DRAIN_PASSES):
        got = _everything()
        total = {"written": total["written"] + got["written"], "removed": total["removed"] + got["removed"],
                 "pending": got["pending"]}
        if not got["pending"]:
            break
    from memory import api as memory
    return {**total, "unstamped": memory.unstamp_not_his()}   # rows stamped as his health that are not his word


def _register() -> None:
    try:
        from memory import api as memory
        memory.register_sleep_phase("records", _everything)
        memory.on_record_read(fresh)
    except Exception as e:  # noqa: BLE001 — without the phase, the save and the start still sync
        logger.debug(f"memory_agent.records: REM phase not registered ({e!r})")


_register()
