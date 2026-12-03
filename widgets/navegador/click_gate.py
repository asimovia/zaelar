"""widgets/navegador/click_gate.py — a browser act that COMMITS him crosses the worker's one consent rule.

A browser act says what it IS. Whoever drives the tab — the worker's model — declares the event type of the act that
commits him (`commits`: one of `COMMITS`, types of `nucleo/events/vocabulary`); an act that declares nothing is a step
of the browsing and runs. Nothing here reads the page to guess what a click is, waits for him or speaks to him.

A declared act is decided as every act that leaves is, by the same readers:

  · the ONE consent rule for its type, with his rules (`consent.decide_act`): `never` refuses it, `allow` runs it;
  · when the rule asks, a sentence of his on the task's row that the call cites (`confirmed_by`, read by
    `exit_risk.his_own_words`: no model, only provenance) is his yes and runs it;
  · else the act is handed BACK to the driver at once, with what to do — ask him one question through its own bridge
    and end its turn. He answers the task, the worker is resumed with his words and repeats the act citing them.

So the question is the worker's own, said once, and his answer reaches the worker that asked. A driver with no task
row (a tab nobody's task owns) has no one to ask through: its declared act is refused.
"""
from __future__ import annotations

#: The event types a browser act may declare — the vocabulary's own web types, never a list of words of a page.
COMMITS = ("web.commit", "payment.authorize")
#: The fields of a browser call that carry the declaration and the sentence of his it cites.
DECLARED, CONFIRMED_BY = "commits", "confirmed_by"

ASK = ("NOT DONE — «{cls}» needs his yes and nothing on this task's row says it. Ask him ONE question that says what "
       "you are about to do, on which site and why (`python -m nucleo.cli.bridge ask \"<question>\"`), and END YOUR "
       "TURN: you are resumed with his answer. If it is a yes, repeat this same act adding "
       "`--confirmed-by \"<his words>\"`.")


def may_act(task_id: str, args: dict | None) -> tuple[bool, str]:
    """(may this act run?, what the driver is told when not). An undeclared act runs: it is a step, not a commit."""
    cls = str((args or {}).get(DECLARED) or "").strip()
    if not cls:
        return True, ""
    if cls not in COMMITS:
        return False, f"NOT DONE — unknown act type «{cls}»: `--commits` takes one of {', '.join(COMMITS)}."
    from nucleo import consent
    from nucleo.workers import exit_risk
    v = consent.decide_act(cls)                       # the ONE rule, with his rules; its own `consent` event
    if v.get("verdict") == consent.REFUSE:
        return _said(task_id, cls, "refused", False, f"NOT DONE — his rule forbids it ({cls}). Tell him so and end.")
    if not consent.asks(v):
        return _said(task_id, cls, str(v.get("why") or "his rule allows it"), True, "")
    uid = _row_of(task_id)
    cited = " ".join(str((args or {}).get(CONFIRMED_BY) or "").split())
    if cited and uid and exit_risk.his_own_words(uid, cited):
        return _said(task_id, cls, "his own words on this task", True, "")
    if not uid:
        return _said(task_id, cls, "no task to ask through", False,
                     f"NOT DONE — «{cls}» needs his yes and this tab belongs to no task of his. End and say so.")
    return _said(task_id, cls, "handed back: ask him", False, ASK.format(cls=cls))


def _row_of(task_id: str) -> str:
    """The task row whose worker drives this tab, or "" (his own browsing, a pilot with no task)."""
    try:
        from nucleo import dispatch
        rec = dispatch.record_by_nav_task(str(task_id))
        return str(getattr(rec, "uid", "") or "") if rec is not None else ""
    except Exception as e:  # noqa: BLE001 — unread: no row, and a declared act with no row is refused
        from loguru import logger
        logger.debug(f"click_gate: the tab's task unread ({e!r})")
        return ""


def _said(task_id: str, cls: str, why: str, ok: bool, told: str) -> tuple[bool, str]:
    """The door's one record of a declared act: its type, the verdict and why."""
    try:
        from voice.observer import emit
        emit("widget", "browser_commit", text=f"{cls} → {'run' if ok else 'not done'} ({why})",
             extra={"id": "navegador", "task": str(task_id), "class": cls, "verdict": "run" if ok else "refused",
                    "why": why})
    except Exception as e:  # noqa: BLE001 — the record never decides the act
        from loguru import logger
        logger.debug(f"click_gate: event not emitted ({e!r})")
    return ok, told
