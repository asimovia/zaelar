"""What a widget says without being asked, by the one door of notices. It is kept until the door has it, and told once."""
from __future__ import annotations

import asyncio

from loguru import logger


def tell(title: str, inner: str, number: int, body: dict, now: int, done) -> None:
    """`done()` when it needs no more: told, already told, or too late to be of use."""
    if body["until"] < now:
        done()
        return
    from nucleo import dispatch
    loop = getattr(dispatch, "_LOOP", None)
    if loop is None or not loop.is_running():       # nobody to tell it to yet: it stays, and the start tells it
        return
    asyncio.run_coroutine_threadsafe(_tell(title, inner, number, body, done), loop)


async def _tell(title: str, inner: str, number: int, body: dict, done) -> None:
    from nucleo.pulse import notices
    key = f"wh:{inner}:{number}:{body['until']}"
    try:
        fresh = notices.by_key(key) is None
        if body["ring"] and fresh:
            _ring(inner)
        got = await notices.notify(title, body["text"], key=key, kind="reminder",
                                   detail={"origin": inner, **({"interrupts": "rule"} if body["urgency"] == "now" else {})})
        if got.get("id") or got.get("channel"):
            done()
    except Exception as e:  # noqa: BLE001 — it stays written, and is tried again
        logger.warning(f"widgets: {inner} could not be heard ({type(e).__name__}: {e})")


def _ring(inner: str) -> None:
    from voice.observer import emit
    emit("widget", "ring", extra={"id": inner})
