"""Only the answer door decides consent. Never retry a failed side message as an answer."""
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


def deliver(p: dict, text: str, *, wait: float = 0.0, proven: str = "", reads: str = "", observed: dict | None = None) -> bool:
    """Deliver to the named owner. Only the answer door can authorize a held act."""
    if p["state"] == _board.WAITING and p.get("ask_id"):
        changes = reads == CHANGES
        from nucleo.cli import worker_api      # words its question does not take: an errand parked on his yes keeps them
        kw = {**({"wait": wait} if wait else {}), **({"choice": ("yes", "no").index(proven)} if proven in ("yes", "no") else {})}
        if observed is not None:
            if observed.get("ask_id") != p["ask_id"] or p.get("gen", observed.get("gen")) != observed.get("gen"):
                return False
            from nucleo.circuit import asked_last, asker
            from nucleo.request import consent_ask
            from conversation.manager.before_model import observation
            # A model verdict cannot supply the missing owner of typed consent.
            typed_pick = proven and (observation.get() or {}).get("typed")
            if ((asker.kind_of(observed) == asker.KIND_CONSENT or observed.get("decides"))
                    and (typed_pick or consent_ask.declared_answer(text, observed.get("options") or None))
                    and not asked_last.last(p["ask_id"], gen=observed.get("gen"))):
                return False
            kw["observed"] = (p["key"], observed)
        if reads == NEITHER and not proven and (sent := _aside(p, text)) is not None:
            return sent
        return bool(worker_api.answer_soon(p["ask_id"], text, changes=changes, **kw)) or _absorbed(p, text, observed)
    if p.get("dispatch"):
        from nucleo import dispatch as _d
        return bool(_d.relay_his_words(p["dispatch"], text, expected=p["key"]))     # THE door for his sentence into a running errand
    return False


def _aside(p: dict, text: str) -> bool | None:
    """Only inline questions have no waiting worker. A failed delivery leaves the question unspent."""
    from nucleo.circuit import asker, ledger
    from nucleo.cli import worker_api_answer as _a, worker_api_resume as _res
    uid, aid = p["key"], p["ask_id"]
    e = _a._entry(aid) or {}
    if e.get("uid") != uid or not text.strip() or not e.get("gen") or p.get("gen", e["gen"]) != e["gen"]:
        return False
    if e.get("inline") or (e.get("retained") or {}).get("kind") == "start":
        return None
    row = ledger.get(uid)
    e["aside"] = text.strip()[:600]
    if not row or not _a._keep(uid, e, waiting=True) or not ledger.resumed(uid, receipt=e):
        return False
    if _res.resume_soon(uid, {**e, "answer": ""}):
        return True
    ledger.waiting(uid, ledger.USER_ANSWER, aid, e.get("question", ""), deadline=row.get("deadline"),
                   now=row.get("waiting_since"), source=(asker.ASK_SLOT, "", e["gen"], e["rev"]))
    return False


def _absorbed(p: dict, text: str, observed) -> bool:
    """Keep refinements with the parked order without relaunching it."""
    try:
        from nucleo.circuit import asker
        from nucleo.dispatch import confirm as _dc
        a = observed if observed is not None else asker.artefact(p["key"]) or {}
        if (a.get("retained") or {}).get("kind") != "start":
            return False
        return bool(_dc.absorb_refinement(str(a.get("task_id") or ""), text, **({"observed": (p["key"], a)} if observed is not None else {})))
    except Exception as e:  # noqa: BLE001 — unread: the question's own answer door takes the words
        logger.debug(f"switchboard: the parked errand did not take the words — {e!r}")
        return False


def stop(procs: list[dict]) -> list[str]:
    """Cancel each row on its owning loop. A foreign loop cannot stop a live session."""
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
