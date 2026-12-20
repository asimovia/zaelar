"""widgets/lifecycle.py: widget lifecycle plus memory integration (V2-017).

The live catalogue owns visibility. Only a completed operation may close an open card and publish a
memory entry. A deletion supersedes the earlier creation or restoration in recall without erasing history.
Widget memory goes through the memory.write facade. Filesystem work runs off the event loop.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import time

from loguru import logger

from . import hidden, runtime, store

from widgets import paths

HERE = paths.BUILTIN_ROOT


def _emit_widget(action: str, wid: str, src: str = "system") -> None:
    """Canvas event (observer -> SSE /events): the frontend closes/updates the card. Best-effort.
    V2-039: `src` = who ordered deletion (flash / user / worker / system)."""
    try:
        from voice.observer import emit
        emit("widget", action, extra={"id": wid, "src": src})
    except Exception:
        pass


def _pill(wid: str, event: str, *fields: str) -> str:
    """A lifecycle pill from fields only: `[widget:<id>] [<event>] <day> · <title> · <what it is for>`. The event is
    a code the reader takes as it is; the words are the widget's own. Never a sentence of ours: the memory is in his
    language, and a frame here would be one language's sentence in every pill (INI-083)."""
    said = [time.strftime("%Y-%m-%d")] + [str(f).strip() for f in fields if str(f or "").strip()]
    return f"[widget:{wid}] [{event}] " + " · ".join(said)


def _mem_write(text: str, importance: float, wid: str = "") -> None:
    """Write a lifecycle event to central memory. `memory.write` enqueues loop-agnostically
    (call_soon_threadsafe), so it is safe from the voice job-thread or the server loop.

    V2-577: when `wid` is given, the new pill supersedes the widget's PRIOR `[widget:<wid>]` pills (the
    V2-565 plumbing, targets from the deterministic `widget_trace_ids` door). Measured 2026-09-04: the
    tombstone landed NEXT TO a still-valid birth announcement, recall served both, and the fix worker
    spent its opening move on a deleted widget. Only the newest chapter of a widget's story stays valid;
    the superseded chain keeps the history — nothing is ever deleted."""
    try:
        from memory import api as memory
        supersedes = memory.widget_trace_ids(wid) if wid else None
        memory.write(text, kind="event", level="mid", importance=importance, supersedes=supersedes, by="door")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"widget lifecycle: memory write skipped: {e}")


def record_created(widget_id: str, spec: str = "") -> None:
    """Register a newly created widget in memory as a recallable event with id, purpose, and date. Called by the
    SlowBrain code agent after generation. Best-effort."""
    wid = (widget_id or "").strip().lower()
    if not wid:
        return
    meta = runtime.get(wid) or {}
    title = meta.get("title") or wid
    what = (meta.get("whenToUse") or "").strip() or (spec or "").strip()[:100]
    _mem_write(_pill(wid, "created", title, what), importance=0.5, wid=wid)


async def delete_widget(widget_id: str, src: str = "system") -> dict:
    """Delete a widget forever: remove its folder (`widgets/<id>/`) and private store (`_data/<id>/`), invalidate
    the catalog, close its card on the canvas, and write the tombstone to memory with history preserved.
    Deterministic, no headless agent. Runs disk I/O in a thread. Never raises.
    V2-039: `src` = who ordered deletion for canvas audit."""
    wid = (widget_id or "").strip().lower()
    if not wid:
        return {"ok": False, "error": "id vacío"}
    meta = runtime.get(wid) or {}
    folder = paths.dir_for(wid) or os.path.join(paths.generated_root(), wid)
    if not meta and not os.path.isdir(folder):
        return {"ok": False, "error": "widget no encontrado"}
    title = meta.get("title") or wid
    what = (meta.get("whenToUse") or "").strip()

    def _rm() -> None:
        # V2-515: ENGINE SOURCE is never removed from disk (measured 2026-08-30: a lab's delete took
        # `widgets/clock` and `widgets/musica` out of the tree). A deletable folder — a generated widget,
        # a fork — is removed as before; a shipped one survives on disk and gets HIDDEN below instead.
        if os.path.isdir(folder) and not paths.is_repo_source(folder):
            try:
                shutil.rmtree(folder)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"widget lifecycle: rmtree {folder} failed: {e}")
        # Whatever still resolves for this id after the rmtree is repo source (the shipped widget itself,
        # or the shipped counterpart a deleted fork was shadowing) → hide it. "Delete" must mean GONE from
        # the catalog, never "back to stock" — coming back is `restore_widget`'s job, on explicit request.
        left = paths.dir_for(wid)
        if left and paths.is_repo_source(left):
            hidden.hide(wid)
        try:
            store.delete(wid)          # its private store dies with it (state.json + media)
        except Exception:
            pass

    await asyncio.to_thread(_rm)
    paths.forget_modules(wid)          # a live process must not keep answering from the deleted code
    runtime.invalidate()               # catalog/identify stop knowing it immediately; the brain will not show it
    _emit_widget("delete", wid, src)   # close the open card on the canvas, with provenance

    # Memory tombstone: do NOT delete history. A recallable event: this widget was deleted on his order, that day.
    _mem_write(_pill(wid, "deleted", title, what), importance=0.55, wid=wid)
    logger.info(f"widget lifecycle: DELETED '{wid}' (folder+store+memory tombstone)")
    return {"ok": True, "id": wid, "title": title}


def restorable_ids() -> list[str]:
    """Ids with something to RESTORE (V2-515): a fork shadowing shipped source, or a hidden ("deleted")
    shipped widget. A purely user-created widget has no shipped version underneath — nothing to restore."""
    gen = paths.generated_root()
    try:
        names = set(os.listdir(gen)) if os.path.isdir(gen) else set()
    except OSError:
        names = set()
    out = []
    for wid in sorted(names | set(hidden.ids())):
        if not os.path.isfile(os.path.join(paths.BUILTIN_ROOT, wid, "manifest.json")):
            continue
        if wid in hidden.ids() or os.path.isfile(os.path.join(gen, wid, "manifest.json")):
            out.append(wid)
    return out


def restorable_id(text: str) -> str:
    """Loose match of the operator's words against what is restorable — by id, or by the SHIPPED manifest's
    name/title/aliases. It must not lean on `runtime.identify`: a hidden widget is out of the catalog (that
    is the point of hiding it), so the normal resolver cannot see exactly the widgets this verb exists for."""
    q = runtime._norm(text or "")
    if not q:
        return ""
    for wid in restorable_ids():
        w = runtime._norm(wid)
        if w and (w in q or q == w):
            return wid
        try:
            man = json.load(open(os.path.join(paths.BUILTIN_ROOT, wid, "manifest.json"), encoding="utf-8"))
        except Exception:
            man = {}
        names = [man.get("name") or "", man.get("title") or ""]
        names += [str(a) for a in (man.get("aliases") or man.get("keywords") or [])]
        if any(runtime._norm(n) and runtime._norm(n) in q for n in names):
            return wid
    return ""


async def restore_widget(widget_id: str, src: str = "system") -> dict:
    """Discard a fork or unhide a widget. Restore always returns the latest shipped version."""
    wid = (widget_id or "").strip().lower()
    if not wid:
        return {"ok": False, "error": "empty id"}
    shipped = os.path.join(paths.BUILTIN_ROOT, wid)
    if not os.path.isfile(os.path.join(shipped, "manifest.json")):
        return {"ok": False, "id": wid, "error": "no shipped version to restore to"}
    fork = os.path.join(paths.generated_root(), wid)
    had_fork = os.path.isdir(fork)
    requested = had_fork or wid in hidden.ids()

    def _restore() -> bool:
        if had_fork and not paths.is_repo_source(fork):
            shutil.rmtree(fork)
        if os.path.lexists(fork):
            return False
        hidden.unhide(wid)
        return paths.dir_for(wid) == shipped and wid not in hidden.ids()

    try:
        restored = await asyncio.to_thread(_restore)
    except OSError as exc:
        logger.warning(f"widget restore failed: {type(exc).__name__}")
        restored = False
    # A partial removal can change what resolves even when the restore failed.
    paths.forget_modules(wid)
    runtime.invalidate()
    if not restored or not (meta := runtime.get(wid)):
        # A partial cleanup may have lost the manifest that made this id eligible for a retry.
        if requested and not os.path.isfile(os.path.join(fork, "manifest.json")):
            try:
                await asyncio.to_thread(hidden.hide, wid)
            except OSError as exc:
                logger.warning(f"widget retry unavailable: {type(exc).__name__}")
        return {"ok": False, "id": wid, "error": "widget restoration not verified"}
    title = meta.get("title") or wid
    _emit_widget("restore", wid, src)  # audit trail: what happened is a RESTORE…
    _emit_widget("delete", wid, src)   # …and the open card (stale fork UI + cached code) must close/flush
    _mem_write(_pill(wid, "restored_fork_discarded" if had_fork else "restored", title), importance=0.5, wid=wid)
    logger.info(f"widget lifecycle: RESTORED '{wid}' to shipped (fork discarded: {had_fork})")
    return {"ok": True, "id": wid, "title": title, "discarded_fork": had_fork}
