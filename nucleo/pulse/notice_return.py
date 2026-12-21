"""One digest per return: what finished, what runs, what waits on him — it INFORMS, never presents a question again
(INI-103-T2). A question already asked keeps its id and its own presentation; the digest names its task, binds no reply,
and its reminder is the question's own (`ask_remind`, the same question)."""
from __future__ import annotations

from loguru import logger

#: How many titles a part names before «and N more».
NAMES = 3


def _titles(rows: list[dict]) -> list[str]:
    return [str(r.get("title") or r.get("goal") or "").strip()[:60] for r in rows if (r.get("title") or r.get("goal"))]


def _named(titles: list[str], more) -> str:
    out = ", ".join(f"«{t}»" for t in titles[:NAMES])
    return out + (more.format(n=len(titles) - NAMES) if len(titles) > NAMES else "")


def parts(since: float) -> dict:
    from nucleo.circuit import ledger
    ts = ledger.store()
    done = ts.tasks_where(states=ts.DONE_STATES, since=since, modes=("now",), limit=50)
    running = ts.tasks_where(states=("pending", "running"), modes=("now",), limit=50)
    asked = ts.tasks_where(states=("waiting",), waiting_for=ledger.USER_ANSWER, limit=50)
    return {"done": _titles(done), "running": _titles(running), "waiting": _titles(asked)}


def line(p: dict, L) -> str:
    """The digest in his language (`return_*` lines), its empty parts left out; "" when there is nothing to tell."""
    said = [L.return_done.format(what=_named(p["done"], L.return_more))] if p["done"] else []
    said += [L.return_running.format(what=_named(p["running"], L.return_more))] if p["running"] else []
    said += [L.return_waiting.format(what=_named(p["waiting"], L.return_more))] if p["waiting"] else []
    return (L.return_head + " " + " ".join(said)).strip() if said else ""


async def tell(dev: str, since: float) -> dict | None:
    """The digest for an absence that began at `since`, through the one ledger; None when there is nothing to tell."""
    from i18n import langs
    from nucleo.pulse import notices
    p = parts(since)
    if not (text := line(p, langs.current_language())[:notices.BODY_LIMIT]):
        return None
    from nucleo.pulse import ran
    return await ran.run("return_digest", dev, "presence", lambda: notices.notify(
        "zaelar", text, key=f"return:{int(since)}", kind="info", push_=False, asks_=False, detail={"origin_dev": dev}),
        done=len(p["done"]), running=len(p["running"]), waiting=len(p["waiting"]))


def back(dev: str, since: float) -> None:
    """A surface came back after an absence that began at `since`: the digest, once, on the engine's loop."""
    try:
        import asyncio

        from nucleo import dispatch
        said = tell(dev, since)
        loop = getattr(dispatch, "_LOOP", None)
        if loop is not None and loop.is_running():
            asyncio.run_coroutine_threadsafe(said, loop)
        else:
            said.close()                       # no engine loop (a unit, a script): nothing to tell it on
    except Exception as e:  # noqa: BLE001 — the rows and the board still say it all; only the digest failed
        logger.warning(f"notice_return: the digest was not told ({e!r})")
