"""One digest per return. Only the last question anchors a reply, but every named question must still stand."""
from __future__ import annotations

import time
from loguru import logger

#: How many titles a part names before «and N more».
NAMES = 3


def _titles(rows: list[dict]) -> list[str]:
    return [str(r.get("title") or r.get("goal") or "").strip()[:60] for r in rows if (r.get("title") or r.get("goal"))]


def _named(titles: list[str], more) -> str:
    out = ", ".join(f"«{t}»" for t in titles[:NAMES])
    return out + (more.format(n=len(titles) - NAMES) if len(titles) > NAMES else "")


def waiting():
    try:
        return list(_waiting())
    except Exception as e:  # noqa: BLE001 — no partial list can safely identify the last question
        logger.warning(f"Return questions unavailable ({type(e).__name__})")
        return []


def _waiting():
    """Take wording and identity together. Row-only questions predate durable generations."""
    from nucleo.circuit import asker, ledger
    from nucleo.pulse import notices
    ts, now = ledger.store(), time.time()
    rows = ts.tasks_where(states=("waiting",), waiting_for=ledger.USER_ANSWER, limit=50, strict=True)
    for r in sorted(rows, key=lambda x: x.get("waiting_since") or 0):
        uid, aid = r["id"], r.get("ask_id")
        if not aid or (r.get("deadline") and r["deadline"] <= now):
            continue
        art = ts.artifact_read(uid, asker.ASK_SLOT) or {}
        if art and (art.get("ask_id") != aid or art.get("state") != "pending" or (art.get("claim") or {}).get("state")):
            continue
        if text := (art.get("question") if art else r.get("ask") or r.get("title")):
            yield str(text), [uid, aid, art.get("gen") or [r.get("waiting_since"), notices.digest(text)]]


def parts(since: float) -> dict:
    from nucleo.circuit import ledger
    ts = ledger.store()
    done = ts.tasks_where(states=ts.DONE_STATES, since=since, modes=("now",), limit=50)
    running = ts.tasks_where(states=("pending", "running"), modes=("now",), limit=50)
    questions = waiting()
    return {"done": _titles(done), "running": _titles(running),
            "waiting": [text for text, _ in questions], "asks": [ref for _, ref in questions]}


def line(p: dict, L) -> str:
    """The digest in his language (`return_*` lines), its empty parts left out; "" when there is nothing to tell."""
    said = [L.return_done.format(what=_named(p["done"], L.return_more))] if p["done"] else []
    said += [L.return_running.format(what=_named(p["running"], L.return_more))] if p["running"] else []
    said += [L.return_waiting.format(what=" · ".join(p["waiting"]))] if p["waiting"] else []
    return (L.return_head + " " + " ".join(said)).strip() if said else ""


async def tell(dev: str, since: float) -> dict | None:
    """The digest for an absence that began at `since`, through the one ledger; None when there is nothing to tell."""
    from i18n import langs
    from nucleo.pulse import notices
    p = parts(since)
    refs, lang = p["asks"], langs.current_language()
    # The deferred voice reads the stored body. Never bind a reply to a question cut off by its limit.
    while len(text := line(p, lang)) > notices.BODY_LIMIT and refs:
        p["waiting"].pop(0)
        refs.pop(0)
    if not text:
        return None
    k, detail = f"return:{int(since)}", {}
    if refs:
        k = f"ask:{refs[-1][1]}:back{int(since)}"
        detail = {"ask_id": refs[-1][1], "return_asks": refs}
    from nucleo.pulse import ran
    return await ran.run("return_digest", dev, "presence", lambda: notices.notify(
        "zaelar", text, key=k, kind="info", push_=False, asks_=False, detail={**detail, "origin_dev": dev}),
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
