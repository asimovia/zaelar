"""nucleo/request/send_errand.py — the method a task's worker follows for ONE act that leaves.

Every act that leaves the machine — a message, a group created, left or changed, an invitation — is a task
(CRIT-T2b, CRIT-T2e): the conversation manager opens it with his words and the act's NAME as its `first_act` (C16),
and its worker reads THIS method (`brief_block`): who each person is (the bridge's `find_contact`), the act with its
declared fields, and nothing else — the engine asks his yes at the exit door, runs it and follows it to its receipt
(`nucleo/request/send_receipt`). `withdraw` takes back what a refused request wrote where he reads it.
"""
from __future__ import annotations

from loguru import logger

#: The playbook a send task follows (`nucleo/workers/prompts/playbook.MESSAGE`).
PLAYBOOK = "message"


def _note(e: Exception) -> None:
    logger.debug(f"send_errand: {type(e).__name__}: {e}")


def withdraw(uid: str) -> bool:
    """His NO (or his stop) to a send: what the refused act would have sent from where he reads it — the draft in her
    chat box — is taken back, with the act the card DECLARES for it (`taken_back_by` on the act his question retained,
    called with the fields both share), once. A refused text left in the box is one tap from being sent, and a later
    «send it» would find it as a draft he had already seen. Measured live 2026-11-18. True when it ran."""
    try:
        from nucleo import on_his_behalf as _ob
        from nucleo.circuit import asker
        from widgets import effects
        entry = asker.artefact(uid)
        held = entry.get("retained") or {}
        wid, act, inner = _ob._resolve(held.get("payload") or {}) if held.get("action") == "widget_data" else ("", "", {})
        acts = effects._manifest(wid).get("actions") or {} if wid else {}
        undo = str((acts.get(act) or {}).get("taken_back_by") or "") if isinstance(acts.get(act), dict) else ""
        if entry.get("taken_back") or not (uid and undo and isinstance(acts.get(undo), dict)):
            return False
        pay = {k: v for k, v in dict(inner or {}).items() if k in (acts[undo].get("payload") or {})}
        from widgets import hooks
        res = hooks.call(wid, "apply_action", undo, pay, wait=hooks.READ_S)        # NONE: it did not run
        ok = bool(isinstance(res, dict) and res.get("ok"))
        from voice.observer import emit
        emit("task", "🧹 he said no — what the request wrote is taken back", text=f"{wid}:{undo}", role="system",
             extra={"id": uid, "ok": ok})                                   # `ok` False: it failed, still owed
        if ok:                                  # only what was taken back is marked: a failed undo stays owed
            asker.keep(uid, {**entry, "taken_back": True})
        return ok
    except Exception as e:  # noqa: BLE001 — the no stands either way
        _note(e)
        return False


def on_claude(task, env: dict) -> str:
    """A send's worker runs on Claude itself (the operator's decision, 2026-11-17): the spec's env carries the mark
    `claude_start` reads, and the model is that rung's. "" for any other task (the chain decides as always)."""
    if str((getattr(task, "context", None) or {}).get("playbook") or "") != PLAYBOOK:
        return ""
    from nucleo.workers.providers import claude_tier
    env[claude_tier.ANTHROPIC_MARK] = "anthropic"
    return str((claude_tier.tier() or {}).get("model") or "")


# ── the brief the worker reads ──────────────────────────────────────────────────────────────────────────────────
def content_review(spec):
    """Composed slots identify authored content in the brief and in receipts."""
    from nucleo.workers.prompts.catalog import words
    return words("content_review") if any(isinstance(v, dict) and v.get("from") == "composed"
                                          for v in (spec.get("slots") or {}).values()) else ""


def _act_steps(wid: str, act: str) -> str:
    """The outbound method includes the declared fields and any content checkpoint."""
    from widgets import effects
    from nucleo.workers.prompts.catalog import words
    spec = (effects._manifest(wid).get("actions") or {}).get(act)
    tpl = str(words("leaving_act_steps") or "")
    if not (tpl and isinstance(spec, dict)):
        return ""
    fields = "; ".join(f"{k} = {v}" for k, v in (spec.get("payload") or {}).items()) or "-"
    tpl = tpl.format(act=f"{wid}:{act}", desc=spec.get("desc") or "", fields=fields,
                     widget=wid, action=act, confirm=words("confirm_step") or "")
    return "\n".join(filter(None, (content_review(spec), tpl)))


def _leaving_first_act(ctx: dict) -> dict:
    """The task's `first_act` when it is an act that leaves — a message too (CRIT-T2e); {} else."""
    fa = ctx.get("first_act") if isinstance(ctx.get("first_act"), dict) else {}
    try:
        from nucleo.request import base
        from widgets import effects
        wid, act = base(str(fa.get("widget") or "")), str(fa.get("action") or "")
        return {**fa, "widget": wid} if wid and act and effects.leaves(wid, act) else {}
    except Exception as e:  # noqa: BLE001 — unreadable: the generic first step stands
        _note(e)
        return {}


def brief_block(context: dict | None) -> str:
    """Only the act name travels from the manager. The worker composes its fields."""
    hint = (context or {}).get("send") or _leaving_first_act(context or {})
    wid, act = str(hint.get("widget") or ""), str(hint.get("action") or "")
    return _act_steps(wid, act) if wid and act else ""


# ── the worker's bridge: whom his word names (`send_contact.py`), for the people an act reaches ─────────────────────
from nucleo.request.send_contact import find_contact  # noqa: E402,F401 — the bridge act, kept under this name
