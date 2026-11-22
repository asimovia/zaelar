"""What a switchboard decision DOES to the process it named: deliver his words, decide the act it held, or stop it.

`route.take` decides; these are the doors it uses — the question's answer door (`worker_api.answer_soon`), the running
worker's relay (`dispatch.relay_his_words`) and the row's ONE cancel door (`dispatch.control.cancel_row`).
"""
from __future__ import annotations

from loguru import logger

from nucleo.switchboard import board as _board

YES, NO, OTHER, FRAGMENT, STOP, STOP_ALL = "yes", "no", "other", "fragment", "stop", "stop_all"
#: How long the turn waits for the sessions' loop to run his stop before it says nothing was stopped.
STOP_S = 2.0


def deliver(p: dict, text: str, kind: str = OTHER) -> bool:
    """Hand `text` to process `p` as he said it: its open question takes it as the answer — a plain yes or no decides
    its retained act at once, as the screen's button does; anything else resumes the task with his words — and a
    running worker takes it as his next words."""
    if str(p.get("ask_id") or "").startswith(_board.STEP):      # his yes or no to a parked step goes to THAT step
        if kind in (YES, NO):
            from nucleo.request.consent_ask import yes_no
            from widgets.navegador import tasks as _nav
            _nav.answer(str(p["ask_id"])[len(_board.STEP):], yes_no()[0 if kind == YES else 1])
            return True
        from nucleo import dispatch as _d      # anything else is for the process that runs it
        return bool(p.get("dispatch")) and bool(_d.relay_his_words(p["dispatch"], text))
    if kind == YES and p.get("ask_id") and not his_yes_to(p, text):    # the model only points: a yes is HIS (C13)
        return False
    if p["state"] == _board.WAITING and p.get("ask_id"):
        if kind == OTHER and _absorbed(p, text):     # an errand parked on his yes takes what he adds; its question stands
            return True
        from nucleo.cli import worker_api
        choice = {YES: 0, NO: 1}.get(kind)          # the caller passes yes/no only for a process waiting on a yes
        return bool(worker_api.answer_soon(p["ask_id"], text, choice))
    if p.get("dispatch"):
        from nucleo import dispatch as _d
        return bool(_d.relay_his_words(p["dispatch"], text))     # THE door for his sentence into a running errand
    return False


#: The row slot of a yes he gave BEFORE the question existed: the send's worker was still getting it ready.
EARLY_YES = "his_yes"


GO_AHEAD = (
    "The operator of a voice assistant asked it for something it will only do after asking him once: {what}. Below are "
    "HIS words about it, in order — the request and what he answered since. Decide whether, in those words, he "
    "EXPLICITLY said that it may go ahead without asking him again — for example «and do it without asking me», "
    "«I already confirm it», «consider it confirmed», «mándalo directamente, no me preguntes», «ya te confirmo que "
    "puedes mandarlo», «sí, créalo, adelante» said to a question about this very thing. Asking for it is NOT that: "
    "the order is the request itself, and he is asked once before it leaves. A line «asked «Q» he answered: A» is "
    "his answer A to the assistant's question Q: a yes to Q («sí», «yes», «vale, hazlo») IS that go-ahead; an answer "
    "that asks something, comments, or speaks of something else is NOT. Only a go-ahead he gave counts; in "
    "doubt, answer false.\n"
    'Reply with JSON only: {{"confirmed": true|false, "why": "<a few words>"}}'
)


def _go_ahead_model(words: str, what: str = "") -> str:
    """The seam of the one question (the suite keeps it offline, `tests/conftest.py`)."""
    from nucleo.memory_agent.processor import llm
    system = GO_AHEAD.format(what=what or "a message is sent to someone")
    return llm.chat_sync("switchboard", system, f"HIS WORDS:\n{words}", max_tokens=50, temperature=0.0, timeout=4.0) or ""


def read_his_go_ahead(rec, what: str = "") -> bool:
    """At the exit door of an act that asks, BEFORE he is asked: did he already give his go-ahead — with the order
    itself («send her a message and I confirm you can send it») or in an answer he gave on this row since («yes,
    create it, go ahead»)? His words on the row are read once by a model that is told WHAT the act is (`what`, the
    event type's own line); a yes is kept in the same slot as a yes said while it was being prepared (`EARLY_YES`), so
    the door takes it the same way, once, and only for a text of his own words. Read once per state of his words: a
    reading that found none is remembered until he says something more. Blocking: call it off the loop. Never raises
    — unread or unsure, the door asks."""
    try:
        import time
        from nucleo.circuit import ledger
        store, uid = ledger.store(), str(getattr(rec, "uid", "") or "")
        row = store.task_get(uid) if uid else None
        if not row or str(row.get("playbook") or "") != "message":
            return False
        slot = store.artifact_get(uid, EARLY_YES) or {}
        his = _his_words(store, uid, row)
        if slot.get("at") or (slot.get("read") and int(slot.get("n") or 0) == len(his)):
            return bool(slot.get("at"))
        yes, why = _read(his, what)
        store.artifact_put(uid, EARLY_YES, {"at": time.time(), "by": "order"} if yes else {"read": time.time(), "n": len(his)})
        _said_go_ahead(uid, yes, why, "🔏 exit door: his go-ahead was in his own words" if yes
                       else "🔏 exit door: no go-ahead in his words — he is asked")
        return yes
    except Exception as e:  # noqa: BLE001
        logger.debug(f"switchboard: his go-ahead unread, he is asked — {e!r}")
        return False


def his_yes_to(p: dict, said: str) -> bool:
    """A yes the model claims for an open question (`task_say is: yes`) is taken only when HIS words — the order and
    what he answered now to THAT question — read as his go-ahead, by the same one reading (`GO_AHEAD`), for any row
    that asks. The verdict is kept in the same slot (`EARLY_YES`) as `answered`, never as a yes a later act could
    take, and said as a `go_ahead` event with its why. Measured on his engine (2026-11-22): «¿Qué tal va lo del
    grupo?» to «¿Te creo el grupo…?» was passed as `is: yes` and the group was created. Unread, late or unsure →
    False: the question stays."""
    try:
        import time
        from nucleo.circuit import ledger
        store, uid = ledger.store(), str(p.get("key") or "")
        row = store.task_get(uid) if uid else None
        if not row or not str(said or "").strip():
            return False
        his = [str(row.get("goal") or ""), f"asked «{p.get('question') or ''}» he answered: {said.strip()}"]
        yes, why = _read(his, str(p.get("question") or p.get("title") or ""))
        store.artifact_put(uid, EARLY_YES, {"answered": time.time(), "confirmed": yes, "why": why[:160]})
        _said_go_ahead(uid, yes, why, "🔏 his answer read as his yes" if yes
                       else "🔏 his answer is not his yes — the question stays")
        return yes
    except Exception as e:  # noqa: BLE001
        logger.debug(f"switchboard: his answer unread, the question stays — {e!r}")
        return False


def not_his_yes(uid: str) -> bool:
    """Was the last claimed yes on this row read as NOT his (`his_yes_to`)? Read off the row's slot."""
    try:
        from nucleo.circuit import ledger
        return (ledger.store().artifact_get(uid, EARLY_YES) or {}).get("confirmed") is False
    except Exception:  # noqa: BLE001
        return False


def _read(his: list[str], what: str) -> tuple[bool, str]:
    """THE one reading of his go-ahead: his words, in order, put to the `GO_AHEAD` question. In doubt, no."""
    import json
    import re
    words = "\n".join(f"- {w.strip()}" for w in his if str(w or "").strip())
    m = re.search(r"\{.*\}", _go_ahead_model(words, what) if words else "", re.S)
    got = json.loads(m.group(0)) if m else {}
    return got.get("confirmed") is True, str(got.get("why") or "")


def _said_go_ahead(uid: str, yes: bool, why: str, label: str) -> None:
    try:
        from voice.observer import emit
        emit("thread", label, text=why[:160], role="system",
             extra={"cat": "flash", "event": "go_ahead", "task_id": uid, "confirmed": yes, "why": why[:160]})
    except Exception as e:  # noqa: BLE001
        logger.debug(f"switchboard: go-ahead event not emitted — {e!r}")


#: The row slot of the text a send's worker last wrote for it (`wrote`), read when his early yes is taken.
WRITTEN = "written_text"


def wrote(rec, action: str, payload: dict | None) -> None:
    """A send's worker wrote text into a card act (the draft, the send itself): kept on its row, so his early yes can
    be checked against what will actually leave. Never raises."""
    try:
        if action != "widget_data":
            return
        from nucleo import on_his_behalf as _ob
        from nucleo.circuit import ledger
        wid, _act, inner = _ob._resolve(payload or {})
        uid, text = str(getattr(rec, "uid", "") or ""), str((inner or {}).get("text") or "").strip()
        if uid and text and str((ledger.store().task_get(uid) or {}).get("playbook") or "") == "message":
            from nucleo.workers import exit_gate     # a write that stays here (the draft he reads) can be taken back
            call = ({"widget": wid, "action": _act, "payload": dict(inner)} if not exit_gate.leaves(wid, _act)
                    else (ledger.store().artifact_get(uid, WRITTEN) or {}).get("call"))
            ledger.store().artifact_put(uid, WRITTEN, {"text": text, **({"call": call} if call else {})})
    except Exception as e:  # noqa: BLE001
        logger.debug(f"switchboard: the written text not kept — {e!r}")


def _his_words(store, uid: str, row: dict | None = None) -> list[str]:
    """Everything he said about this request, in order: the order, what he added while it ran, what he answered."""
    from nucleo.circuit import ask_trace
    from nucleo.workers import task_record
    row = row if row is not None else (store.task_get(uid) or {})
    return [w for w in [str(row.get("goal") or "")]
            + [str(r.get("text") or "") for r in (store.artifact_get(uid, task_record.SAID_SLOT) or [])]
            + ask_trace.his_answers(uid) if w.strip()]


def _his_own(store, uid: str) -> bool:
    """Is the text that will leave made of HIS words — said in his order or in what he added to it? A yes given before
    the question covers what he dictated, never a text the agent composed (that one he is shown and asked about)."""
    from nucleo import matching
    text = matching.norm_text(str((store.artifact_get(uid, WRITTEN) or {}).get("text") or ""))
    return bool(text) and any(text in matching.norm_text(h) for h in _his_words(store, uid))


def took_early_yes(uid: str) -> bool:
    """The exit door's read of that yes — ONCE: it answers one question, the next send is asked about again. It holds
    only for a text that is his own words."""
    try:
        from nucleo.circuit import ledger
        store = ledger.store()
        if not (uid and (store.artifact_get(uid, EARLY_YES) or {}).get("at")):
            return False
        store.artifact_put(uid, EARLY_YES, {})
        return _his_own(store, uid)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"switchboard: his early yes unread — {e!r}")
        return False


def _absorbed(p: dict, text: str) -> bool:
    """A process parked at its START question («shall I?») and words of his that are neither a yes nor a no: they are
    part of what he asked — a detail, a change — and travel with the errand when his yes relaunches it
    (`confirm.absorb_refinement`). Nothing new is started for them and the question is not asked again."""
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


def _line(key: str, about: str = "") -> str:
    """The line he hears for what his words did, WORDED for him (`nucleo/wording`): the language's own line is the
    example and the last resort, never the sentence said every time. Blocking — call it off the loop."""
    from i18n import langs
    from nucleo import wording
    lang = langs.current_language()
    plain = str(getattr(lang, key, "") or getattr(lang, "answer_taken", "") or "")
    fact = wording.FACTS.get(key, "")
    return wording.word(fact, examples=(plain,), about=about, fallback=plain) if fact else plain

