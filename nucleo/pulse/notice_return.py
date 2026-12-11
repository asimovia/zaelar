"""What he finds when he comes back (T-pulse-tells-him §3 G3 and §5, operator 2026-12-11; node 4.849).

With every interface closed the pulse says nothing and waits (`pulse/ask_remind`). When a surface comes back after
being gone longer than `screens.GONE_AFTER_S` — its stream attaches, or he types or speaks from it — ONE digest is
told through the one ledger (`notices.notify`, keyed per absence): what ended since he left, what still runs, and
the questions that wait on him, the last asked named last. When it names questions it IS the last of them told: its
identity is `ask:<ask_id>:back<since>` (`mouth.ask_of` reads the question), so his bare yes right after it answers it
(C13c) — on a typed return as on a stream.
Read from the rows, never from what was said; nothing to tell, nothing said. It ends, resumes or judges nothing.
"""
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
    """`{done, running, waiting}` read from the rows: ended since `since`, working now, waiting on his answer."""
    from nucleo.circuit import ledger
    ts = ledger.store()
    done = ts.tasks_where(states=ts.DONE_STATES, since=since, modes=("now",), limit=50)
    running = ts.tasks_where(states=("pending", "running"), modes=("now",), limit=50)
    waiting = ts.tasks_where(states=("waiting",), waiting_for="user_answer", limit=50)
    waiting = [r for r in sorted(waiting, key=lambda r: int(r.get("waiting_since") or 0)) if r.get("ask") or r.get("title")]
    return {"done": _titles(done), "running": _titles(running),
            "waiting": [str(r.get("ask") or r.get("title") or "") for r in waiting],   # the last asked last
            "asks": [str(r.get("ask_id") or "") for r in waiting]}


def line(p: dict, L) -> str:
    """The digest in his language (`return_*` lines), its empty parts left out; "" when there is nothing to tell."""
    said = [L.return_done.format(what=_named(p["done"], L.return_more))] if p["done"] else []
    said += [L.return_running.format(what=_named(p["running"], L.return_more))] if p["running"] else []
    said += [L.return_waiting.format(what=" · ".join(p["waiting"]))] if p["waiting"] else []
    return (L.return_head + " " + " ".join(said)).strip() if said else ""


def key(p: dict, since: float) -> tuple[str, dict]:
    """The digest's identity: the last asked question it names, told (`ask:<id>:back<since>`), else its own."""
    ask = next((a for a in reversed(p.get("asks") or []) if a), "")
    return (f"ask:{ask}:back{int(since)}", {"ask_id": ask}) if ask else (f"return:{int(since)}", {})


async def tell(dev: str, since: float) -> dict | None:
    """The digest for an absence that began at `since`, through the one ledger; None when there is nothing to tell."""
    from i18n import langs
    from nucleo.pulse import notices
    p = parts(since)
    if not (text := line(p, langs.current_language())):
        return None
    k, detail = key(p, since)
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
