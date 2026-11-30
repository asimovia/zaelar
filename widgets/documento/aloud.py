"""The sheet read ALOUD (INI-042 H3): the document PRODUCES on the audio channel, as the music card does.

`read` marks the reading on (`reading`: on · at · walk) and starts the walk; the manifest's `runtime` declares it a
producer, so the global stop and the stopped-agent gate hold for it with no line of its own, and the act's receipt says
it SOUNDS (the reply is written, never spoken over it). The walk hands one paragraph at a time to the voice
(`voice_mouth.passage`: never begun over his voice, fed to the echo guard), so the echo guard and the voice's cut rule
compare his words against the paragraph that sounds, never a whole chapter. The place (`at`) and the card's focus move
when a paragraph ends whole; his voice over one, his voice up before the next, a stop or a new document ends the
reading with the place kept, and `resume` goes on from there. The chapter is never a line of ours.
"""
from __future__ import annotations

import asyncio
import threading
import time

from .. import store
from . import data as _d


def voice() -> bool:
    """Is there a live voice to read on? With none nothing can be read aloud."""
    from nucleo.conversation_host import voice_mouth
    return voice_mouth.live()


def start(walk: str) -> None:
    """The walk of the reading `walk`, on the loop the act runs on — or its own thread when none runs."""
    try:
        asyncio.get_running_loop().create_task(run(walk))
    except RuntimeError:
        threading.Thread(target=asyncio.run, args=(run(walk),), daemon=True, name="documento-aloud").start()


def _mine(db: dict, walk: str) -> dict | None:
    """The reading while THIS walk still owns it — None once it was stopped, replaced by another walk or by another
    document (`rev`: a `show`; an `append` keeps the document, and the walk reads it too)."""
    r = db.get("reading") if isinstance(db.get("reading"), dict) else {}
    return r if r.get("on") and r.get("walk") == walk and r.get("rev") == int(db.get("rev") or 0) else None


def _step(walk: str, *, at: int | None = None, on: bool = True) -> bool:
    """Move this walk's reading (its place, on/off — and the card's focus to the place) as ONE read-modify-write;
    False: the reading is not this walk's now."""
    from .actions import _paragraphs
    with store.mutating(_d.WIDGET_ID):
        db = _d._load()
        r = _mine(db, walk)
        if r is None:
            return False
        db["reading"] = {**r, "on": on, **({} if at is None else {"at": at})}
        if on and at is not None and (nxt := next((p for p in _paragraphs(str(db.get("body") or ""))[at:] if p), "")):
            db["focus"] = {"text": nxt[:160], "at": time.time()}    # the card follows the voice
        store.save(_d.WIDGET_ID, _d._stamp(db))
        return True


def _next(walk: str) -> tuple[int, str] | None:
    """Where this walk stands and the paragraph to say there — None when it is no longer its own."""
    from .actions import _paragraphs
    with store.mutating(_d.WIDGET_ID):
        db = _d._load()
        r = _mine(db, walk)
        if r is None:
            return None
        paras, at = _paragraphs(str(db.get("body") or "")), int(r.get("at") or 0)
    while at < len(paras) and not paras[at]:
        at += 1
    return at, (paras[at] if at < len(paras) else "")


async def run(walk: str) -> None:
    """Say the paragraphs from the reading's place to the end, one at a time; each one that ends whole moves the place."""
    from nucleo.conversation_host import voice_mouth
    while (got := _next(walk)) is not None:
        at, text = got
        if not text:
            _step(walk, at=at, on=False)               # read to its end
            return
        if await voice_mouth.passage(text) != "played":
            _step(walk, on=False)                      # cut, his voice, lost: this paragraph again on `resume`
            return
        if not _step(walk, at=at + 1):
            return                                     # stopped or replaced while it sounded


def stop() -> None:
    """The reading's suspend: off, its place kept; what sounds is cut through the voice's own stop."""
    with store.mutating(_d.WIDGET_ID):
        db = _d._load()
        r = db.get("reading") if isinstance(db.get("reading"), dict) else {}
        if not r.get("on"):
            return
        db["reading"] = {**r, "on": False}
        store.save(_d.WIDGET_ID, _d._stamp(db))
    from nucleo.conversation_host import voice_mouth
    voice_mouth.stop()
