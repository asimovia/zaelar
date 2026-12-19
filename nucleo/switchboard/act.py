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
#: The manager's ONE verdict on his words to a process that waits on his answer (`task_say` `reads`, INI-083 N14):
#: they ANSWER its question, they CHANGE what it does, or neither — the worker receives the words without a grant.
ANSWERS, CHANGES, NEITHER = "answers", "changes", "neither"


def deliver(p: dict, text: str, *, wait: float = 0.0, proven: str = "", reads: str = "") -> bool:
    """Deliver to the named owner. Only the answer door can authorize a held act."""
    if p["state"] == _board.WAITING and p.get("ask_id"):
        changes = reads == CHANGES
        from nucleo.cli import worker_api      # words its question does not take: an errand parked on his yes keeps them
        from nucleo.cli import worker_api_answer as _a
        if _a.bound_elsewhere(p["ask_id"], _a._entry(p["ask_id"]) or {}):
            _a._refused(p["ask_id"], _a.ELSEWHERE, say=False)
            return False                       # his entry answers another question: nothing taken, nothing absorbed
        kw = {**({"wait": wait} if wait else {}), **({"choice": ("yes", "no").index(proven)} if proven in ("yes", "no") else {})}
        aside = reads == NEITHER and not proven and _aside(p["ask_id"], text)    # no answer: its worker reads them, its question stands
        return aside or bool(worker_api.answer_soon(p["ask_id"], text, changes=changes, **kw)) or _absorbed(p, text)
    if p.get("dispatch"):
        from nucleo import dispatch as _d
        return bool(_d.relay_his_words(p["dispatch"], text))     # THE door for his sentence into a running errand
    return False


def _aside(ask_id: str, text: str) -> bool:
    """Words for a waiting task that answer nothing reach the worker that owns it; its question stays unanswered and unfiled, so they grant nothing and never count toward the bound on asking it again."""
    from nucleo.circuit import ledger
    from nucleo.cli import worker_api_answer as _a, worker_api_resume as _res
    uid = str((e := _a._entry(ask_id) or {}).get("uid") or "")
    if not uid or not text.strip() or e.get("inline") or (e.get("retained") or {}).get("kind") == "start" or _a.refusal(ask_id, None, None, False, addressed=True):
        return False                           # a question of ours or a start question has no worker: the answer door reads them
    e["aside"] = text.strip()[:600]
    _a._keep(uid, e)                           # still pending: only an answered question is filed
    ledger.resumed(uid)
    return bool(_res.resume_soon(uid, {**e, "answer": ""}))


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
                ok = control.cancel_row(p["key"]) == "cancelled"
            if ok:
                ended.append(p["key"])
                __import__("nucleo.request.send_errand", fromlist=["x"]).withdraw(p["key"])
        except Exception as e:  # noqa: BLE001 — one process that would not stop never keeps the others running
            logger.warning(f"switchboard: could not stop {p['key']} — {e!r}")
    return ended
