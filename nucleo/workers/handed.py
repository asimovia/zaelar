"""nucleo/workers/handed.py — the values of HIS data the engine handed a worker session, kept on its task row.

A worker reads his memory (`cli.mem recall`) and the widgets that hold his data (`read_widget`, `rows list` of the
ones that `offer` a read: contacts, agenda, messages) to do its task. When the task builds a widget, what it read must
reach the widget through a declared read (`uses`), never as a copy in its files: the install door compares the draft
against these values, by identity (`nucleo/cli/worker_api_widget.py`).

A value is the IDENTITY of one of his records: a memory line's text and who it is about, a row's label (the field its
collection declares as `label`, else `title`/`name`). Never the rest of a row (a status, a type: vocabulary any widget
may spell), never a string under `MIN_CHARS`. Kept per source — `memory` or the widget read — in the row's artefact
slot `handed`.
"""
from __future__ import annotations

from loguru import logger

SLOT = "handed"
MEMORY = "memory"
MIN_CHARS = 4
CAP = 400           # values kept per row: the newest are dropped past it, and the row says it was cut


def strings(answer, keys: set[str]) -> list[str]:
    """The strings an answer holds under `keys`, at any depth, each once, in order."""
    out: list[str] = []

    def walk(v):
        if isinstance(v, dict):
            for k, x in v.items():
                s = x.strip() if isinstance(x, str) and k in keys else ""
                if len(s) >= MIN_CHARS and any(ch.isalnum() for ch in s) and s not in out:
                    out.append(s)
                walk(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)
    walk(answer)
    return out


def label_keys(wid: str) -> set[str]:
    """The fields that name a row of `wid`'s collections — empty when `wid` holds none of his data."""
    from widgets import access, rows
    if wid not in access.holders():
        return set()
    return {"title", "name"} | {str(c.get("label")) for c in rows.declared(wid).values() if isinstance(c, dict) and c.get("label")}


def note_memory(rec, lines) -> None:
    note(rec, MEMORY, lines, {"text", "entity"})


def note_widget(rec, wid: str, answer) -> None:
    keys = label_keys(wid)
    if keys:
        note(rec, wid, answer, keys)


def note(rec, source: str, answer, keys: set[str]) -> None:
    """This session was handed `answer` from `source` (`memory`, or the widget it read); `keys` name his records."""
    uid = str(getattr(rec, "uid", "") or "")
    got = strings(answer, keys)
    if not uid or not got:
        return
    try:
        from nucleo.circuit import ledger
        kept = of(uid)
        by = kept.setdefault("by", {})
        room = CAP - sum(len(v) for v in by.values())
        new = [s for s in got if s not in by.get(source, [])]
        by.setdefault(str(source), []).extend(new[:max(0, room)])
        kept["cut"] = bool(kept.get("cut")) or len(new) > room
        ledger.store().artifact_put(uid, SLOT, kept)
    except Exception as e:  # noqa: BLE001 — the read already happened; the install door reads what was kept
        logger.debug(f"workers.handed: row {uid} not written ({e!r})")


def of(uid: str) -> dict:
    """What row `uid` was handed: {"by": {source: [values]}, "cut": bool}, or {}."""
    try:
        from nucleo.circuit import ledger
        got = ledger.store().artifact_get(str(uid), SLOT) if uid else None
        return dict(got) if isinstance(got, dict) else {}
    except Exception as e:  # noqa: BLE001
        logger.debug(f"workers.handed: row {uid} unread ({e!r})")
        return {}
