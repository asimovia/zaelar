"""server/screens_api.py — the HTTP face of `voice/screens.py` (V2-792: one agent, one voice, many screens).

  · `POST /api/chat`           — a typed line from ANY screen, into the one conversation (a `LOG:` line is a note
                                 on the timeline, never a turn — `nucleo/input/support_note.py`).
  · `POST /api/screens/beat`   — a screen says whether it is visible (sent on `visibilitychange`) and whether its
                                 camera runs (`camera`, V2-932), what its face just did and saw (`face`, names,
                                 V2-928), and, with
                                 `present`, that a person is connected there (`presence.js`, once a minute), or,
                                 with `left`, that the app on his phone was put away.
  · `POST /api/screens/bring`  — «bring it here»: a card that plays on one screen at a time moves to this one.
  · `GET  /api/screens`        — which screens are open, which holds the voice, which one is active.
"""
from __future__ import annotations

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse

from voice import screens
from voice.observer import emit

router = APIRouter()


def _single(card_id: str) -> bool:
    from widgets import screen_policy
    return screen_policy.of_card(card_id) == screen_policy.SINGLE


screens.register_policy(_single)     # the voice layer asks the widgets' own declaration, never a list of its own


@router.post("/api/chat")
async def chat(text: str = Body(..., embed=True), dev: str = Body("", embed=True),
               cid: str = Body("", embed=True)) -> JSONResponse:
    """Deliver a typed line to the live session, whichever screen typed it.

    The surface holding the voice types through its LiveKit data channel, as before. Every other surface has no
    room — the voice lock gives a room to one surface — so its typed line used to sit in a queue waiting for a
    connection the lock would never grant. `ok:false, reason:"no_session"` means nobody holds a live session: the
    caller then brings the voice up itself, which is the only way a session exists. `cid`: the line's id on the
    screen that typed it — the conversation manager takes it as the line's own (a repeated one is the same line); it
    is checked for its shape and never names an owner."""
    from nucleo import runstate
    from nucleo.input import support_note
    if support_note.record(str(text or ""), screens.clean(dev)):
        return JSONResponse({"ok": True, "note": True})   # a `LOG:` line is written on the timeline, never a turn
    if runstate.stopped():
        return JSONResponse({"ok": False, "reason": "stopped"}, status_code=409)
    from nucleo.energy import lease as energy_lease
    if not energy_lease.check("llm"):        # out of credit: a typed line would only reach a model that may not think
        return JSONResponse({"ok": False, "reason": "starting" if energy_lease.asking() else "no_credit"},
                            status_code=503 if energy_lease.asking() else 402)
    t = str(text or "").strip()             # whole: a line he typed is never cut
    if not t:
        return JSONResponse({"ok": False, "reason": "empty"}, status_code=400)
    if not await screens.deliver_typed(t, dev, cid=cid):
        screens.note_unheld(t, dev)      # on the timeline once: a line that waits leaves a trace of its wait
        return JSONResponse({"ok": False, "reason": "no_session"})
    return JSONResponse({"ok": True})


@router.post("/api/screens/beat")
def beat(payload: dict = Body(...)) -> dict:
    dev = (payload or {}).get("dev")
    visible, camera = (payload or {}).get("visible"), (payload or {}).get("camera")
    face = (payload or {}).get("face")
    if isinstance(face, list):            # V2-928: what the face just did and saw — names only, cleaned here
        from nucleo.self import face_recent
        face = face_recent.clean(face)
    screens.beat(dev, visible=visible if isinstance(visible, bool) else None,
                 camera=camera if isinstance(camera, bool) else None,   # V2-932: «look at me» running, a flag
                 face=face if isinstance(face, list) else None)
    if (payload or {}).get("left") and visible is False:
        screens.left(dev)             # the phone app went to the background or was closed: the person left
    elif (payload or {}).get("touched"):
        screens.touched(dev)
    elif (payload or {}).get("present") and visible is True:
        screens.present(dev)          # a visible tab with its stream open: a connected person (nucleo/idle_stop.py)
    return {"ok": True}


@router.post("/api/screens/bring")
def bring(id: str = Body(..., embed=True), dev: str = Body("", embed=True)) -> dict:
    """The asking screen has just opened the card; every other screen that has it open lets it go. One event,
    addressed by `to`, so the order is the same whether the operator tapped a chip or said «tráelo aquí»."""
    d = screens.clean(dev)
    cid = str(id or "").strip()[:120]
    if not d or not cid:
        return {"ok": False}
    screens.touched(d)
    if screens.note_playing(cid, d) == d:
        return {"ok": True, "to": d, "already": True}     # the server announced this move when the order landed
    emit("screens", "moved", extra={"id": cid, "to": d, "origin_dev": d})
    return {"ok": True, "to": d}


@router.get("/api/screens")
def list_screens() -> dict:
    return {"screens": screens.open_screens(), "voice": screens.holder(), "active": screens.current()}
