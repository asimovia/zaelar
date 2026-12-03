"""What his words DO to the process the model named: they are delivered to it, or they stop it.

The doors used — the question's answer door (`worker_api.answer_soon`), the running worker's relay
(`dispatch.relay_his_words`) and the row's ONE cancel door (`dispatch.control.cancel_row`). Nothing here reads his
words: whether they decide a held act is the answer door's, and what else they mean is the worker's.
"""
from __future__ import annotations

from loguru import logger
from nucleo.switchboard import board as _board

#: How long the turn waits for the sessions' loop to run his stop before it says nothing was stopped.
STOP_S = 2.0
#: How long the turn that answers a one-step question of its own waits for the act to run, to say what it did (P4).
ANSWER_S = 8.0


def deliver(p: dict, text: str, *, wait: float = 0.0, proven: str = "") -> bool:
    """Hand `text` to process `p` as he said it, unread: its open question takes it at the answer door
    (`worker_api.answer_soon` — there only one of the question's two declared answers decides the act it held, and
    anything else resumes its worker with his words), a step parked on his OK takes its declared answer the same way,
    and a running worker takes it as his next words. Nothing of the model's stands in for his answer: no pick, no
    reading — only his words, when they ARE one of the row's two declared answers (V2-950 P4), or START with its yes and
    the model's `is: yes` agrees (`consent_ask.vouched_yes`, INI-042 H2: `is` only vetoes). `wait`: the turn that
    answers waits that long for what ran, to say it (P4). `proven`: the ONE proof path — the host already proved this
    question the last he heard and his words its declared answer (`routing.answered`, P6), handed on as that answer's
    pick, so the answer door never re-reads «last said» after the acknowledgement is noted; `no` also for words that
    are not his yes to a one-step act of ours (`consent_ask.unconfirmed`): nothing it held runs."""
    if str(p.get("ask_id") or "").startswith(_board.STEP):      # a parked step: its declared answer goes to THAT step
        from nucleo.request.consent_ask import declared_answer
        if declared_answer(text):
            from widgets.navegador import tasks as _nav
            _nav.answer(str(p["ask_id"])[len(_board.STEP):], text)
            return True
        from nucleo import dispatch as _d      # anything else is for the process that runs it
        return bool(p.get("dispatch")) and bool(_d.relay_his_words(p["dispatch"], text))
    if p["state"] == _board.WAITING and p.get("ask_id"):
        from nucleo.cli import worker_api      # words its question does not take: an errand parked on his yes keeps them
        kw = {**({"wait": wait} if wait else {}), **({"choice": ("yes", "no").index(proven)} if proven in ("yes", "no") else {})}
        return bool(worker_api.answer_soon(p["ask_id"], text, **kw)) or _absorbed(p, text)
    if p.get("dispatch"):
        from nucleo import dispatch as _d
        return bool(_d.relay_his_words(p["dispatch"], text))     # THE door for his sentence into a running errand
    return False


def _absorbed(p: dict, text: str) -> bool:
    """A process parked at its START question («shall I?») and words of his its answer door did not take (neither of
    its two declared answers): they are part of what he asked — a detail, a change — and travel with the errand when
    his yes relaunches it (`confirm.absorb_refinement`). Nothing new is started for them and the question stands."""
    try:
        from nucleo.circuit import asker
        from nucleo.dispatch import confirm as _dc
        a = asker.artefact(p["key"]) or {}
        if (a.get("retained") or {}).get("kind") != "start":
            return False
        return bool(_dc.absorb_refinement(str(a.get("task_id") or ""), text))
    except Exception as e:  # noqa: BLE001 — unread: the question's own answer door takes the words
        logger.debug(f"switchboard: the parked errand did not take the words — {e!r}")
        return False


def stop(procs: list[dict]) -> list[str]:
    """His stop for these processes, through the row's ONE cancel door (`dispatch.control.cancel_row`, the screen's
    button): a running or queued worker is signalled and killed past its grace, a waiting question is closed, the row
    ends `cancelled`. Returns the keys it ended. The door runs on the loop that OWNS the sessions (the turn may be on
    another one): a session stopped from a foreign loop is not stopped."""
    import asyncio

    from nucleo import dispatch
    owner = getattr(dispatch, "_LOOP", None)
    try:
        here = asyncio.get_running_loop()
    except RuntimeError:
        here = None
    if owner is None or owner is here or not owner.is_running():
        return _stop_here(procs)

    async def _on_owner() -> list[str]:
        return _stop_here(procs)
    try:
        return asyncio.run_coroutine_threadsafe(_on_owner(), owner).result(timeout=STOP_S)
    except Exception as e:  # noqa: BLE001 — unreached: nothing is claimed, and Flash takes the turn
        logger.warning(f"switchboard: the stop did not reach the sessions' loop — {e!r}")
        return []


def _stop_here(procs: list[dict]) -> list[str]:
    from nucleo.dispatch import control
    ended = []
    for p in procs:
        try:
            if p["key"].startswith("session:"):                       # a live session with no row yet
                ok = control.cancel_session(p["dispatch"], reason="operator")
            else:
                ok = control.cancel_row(p["key"], outcome="stopped by his word") == "cancelled"
            if ok:
                ended.append(p["key"])
                __import__("nucleo.request.send_errand", fromlist=["x"]).withdraw(p["key"])
        except Exception as e:  # noqa: BLE001 — one process that would not stop never keeps the others running
            logger.warning(f"switchboard: could not stop {p['key']} — {e!r}")
    return ended
