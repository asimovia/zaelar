"""nucleo/workers/exit_risk.py — what the exit door ASKS: the risk an act declares, and the act's own question (V2-931).

Measured on his engine (2026-11-18): «create a WhatsApp group with her called X» crossed the message door, which asked
every act that leaves the same way — three times, each as «the message for her is written — shall I send it?». Asking
is read here off what the act's EVENT TYPE declares (`nucleo/events/vocabulary`), never off its name: a type declared
harmless runs on his order; a message, and any act of no declared type, asks once — with the act's OWN question.
"""
from __future__ import annotations

from loguru import logger


def klass(wid: str, act: str, inner: dict | None) -> str:
    """The act's declared EVENT TYPE with its channel (`messaging.create_group@whatsapp`): the manifest's class, refined
    by the card's own `consent_scope` for this call. "" when the act declares none."""
    try:
        from nucleo.acts import frontend as _fe
        from widgets import runtime
        sp = ((runtime.get(wid) or {}).get("actions") or {}).get(act)
        return str(_fe._policy_key(wid, act, sp if isinstance(sp, dict) else {}, dict(inner or {})) or "")
    except Exception as e:  # noqa: BLE001 — unread: no class, and an act of no class asks
        logger.debug(f"exit_gate: the class of {wid}:{act} unread ({e!r})")
        return ""


def family(wid: str, act: str, inner: dict | None = None) -> str:
    """The lines he hears for this act (`nucleo/wording.LINES`): "send" for a message, "act" for anything else. Read
    off the type its MANIFEST declares — a group born with a first message asks like a send and is still told as a
    group — else off what its card says this call is."""
    from nucleo.events import vocabulary as _evoc
    declared = ""
    try:
        from widgets import effects
        sp = (effects._manifest(wid).get("actions") or {}).get(act)
        declared = str((sp or {}).get("consent_class") or "") if isinstance(sp, dict) else ""
    except Exception as e:  # noqa: BLE001
        logger.debug(f"exit_risk: the manifest of {wid}:{act} unread ({e!r})")
    return _evoc.says(declared or klass(wid, act, inner))


def his_rule(cls: str) -> str:
    """HIS standing rule for this type and channel — a row he wrote, never the factory's: `allow` · `ask` · `never`,
    "" when he wrote none (the declared risk decides)."""
    try:
        import rules
        from nucleo import consent
        row = rules.deciding_rule(consent._anchors(cls)) if cls else None
        v = str((row or {}).get("value") or "").strip().lower()
        return v if row and row.get("source") != "default" and v in ("allow", "ask", "never") else ""
    except Exception as e:  # noqa: BLE001 — his rules unread: the declared type stands
        logger.debug(f"exit_risk: his rule for {cls} unread ({e!r})")
        return ""


#: The field of a leaving call that carries the sentence of HIS the worker read as his confirmation.
CONFIRMED_BY = "confirmed_by"


def his_own_words(uid: str, phrase: str) -> bool:
    """Is `phrase` something HE said on this row — whole words in a row, accents and case aside — among what the engine
    recorded as his: the sentence that commissioned it, what he added while it ran, what he answered? The one reader
    of a worker's «he confirmed it» (a cited sentence at the exit door, `confirm_send`): no model, only provenance."""
    try:
        import re
        from nucleo import matching
        from nucleo.circuit import ask_trace, ledger
        from nucleo.workers import task_record
        st, flat = ledger.store(), lambda t: " ".join(re.findall(r"\w+", matching.norm_text(str(t or ""))))
        said = flat(phrase)
        row = (st.task_get(uid) or {}) if uid and said else {}
        his = [((row.get("progress") or {}).get(ledger.CARD) or {}).get("heard")] + [
            r.get("text") for slot in (task_record.SAID_SLOT, ask_trace.ANSWERS) for r in (st.artifact_get(uid, slot) or [])
        ] if row else []
        return any(f" {said} " in f" {flat(h)} " for h in his)
    except Exception as e:  # noqa: BLE001 — unread: not his, he is asked
        logger.debug(f"exit_risk: his words on {uid} unread ({e!r})")
        return False


def asks_by_itself(wid: str, act: str, inner: dict | None) -> bool:
    """Does this leaving act ask him before it runs? HIS rule for the type and channel comes first (`his_rule`:
    `allow` runs it, `ask` asks); with none, the RISK its event type declares (`nucleo/events/vocabulary`): a type
    declared harmless — reversible, carrying nothing he did not say: a group created with people he named — runs on
    his order; anything else, and any act of no declared type, asks once."""
    from nucleo.events import vocabulary as _evoc
    cls = klass(wid, act, inner)
    if (mine := his_rule(cls)):
        return mine != "allow"
    if not cls or _evoc.asks_by_itself(cls):
        return True
    try:
        from nucleo import consent
        return consent.class_policy(cls) == "ask"
    except Exception as e:  # noqa: BLE001 — his rules unread: the declared type stands
        logger.debug(f"exit_gate: his rule for {cls} unread ({e!r})")
        return False


def own_question(wid: str, act: str, inner: dict | None) -> str:
    """The act's OWN declared question (`confirm_q`, in his language) with what this call carries in its blanks, and
    the words it would send when it carries any. "" when the act declares none."""
    try:
        from nucleo.request import consent_ask
        tpl = consent_ask.question(wid, act, inner)
        if not tpl:
            return ""
        vals = {k: (", ".join(str(x.get("name") if isinstance(x, dict) else x) for x in v)
                    if isinstance(v, (list, tuple)) else str(v)) for k, v in (inner or {}).items()}
        vals.update(_card_values(wid, act, inner))
        q = tpl.format_map(type("_Blank", (dict,), {"__missing__": lambda self, k: ""})(vals)).strip()
        text = " ".join(str((inner or {}).get("text") or "").split())
        return f"{q} «{text[:160]}»" if q and text and text not in q else q
    except Exception as e:  # noqa: BLE001
        logger.debug(f"exit_gate: the act's own question unread ({e!r})")
        return ""


def _card_values(wid: str, act: str, inner: dict | None) -> dict:
    """The blanks the CARD fills for this call (its data module's `confirm_values(action, payload)`, when it declares
    one): what it found for the call's words, so he confirms the thing that will be acted on. {} otherwise."""
    try:
        import importlib
        card = str(wid or "").split("::", 1)[0].strip().lower()
        hook = getattr(importlib.import_module(f"widgets.{card}.data"), "confirm_values", None)
        got = hook(str(act or ""), dict(inner or {})) if callable(hook) else None
        return {str(k): str(v) for k, v in got.items() if str(v)} if isinstance(got, dict) else {}
    except Exception as e:  # noqa: BLE001 — unread: the call's own words fill the blanks
        logger.debug(f"exit_risk: the card's values for {wid}:{act} unread ({e!r})")
        return {}


def ready_question(wid: str, act: str, inner: dict, cls: str = "") -> str:
    """The door's ONE question, in his language. A message READS its text: «To <her>: «<text>». Shall I send it?»,
    naming his contact by the WHOLE name he keeps her under (never a raw id, never a first name two people share) and the
    channel it leaves by, as the card resolves them (`confirm_values`); with several people, all. A call that carries
    no text of its own (a draft sent by name) reads the text the card says it will send.
    An act whose declared type is not a message asks its OWN declared question — never the message's sentence."""
    from nucleo import on_his_behalf as _ob
    if family(wid, act, inner) != "send" and (q := own_question(wid, act, inner)):
        return q
    card = _card_values(wid, act, inner)              # the person and channel the card resolves the call to
    who = card.get("who") or _ob.shown_who(wid, act, inner) or ", ".join(_ob.who_of(wid, act, inner)) or ""
    who = f"{who} ({card['channel']})" if who and card.get("channel") else who
    try:
        from i18n import langs as _lg
        tpl = str(getattr(_lg.current_language(), "send_ready_confirm", "") or "")
        text = " ".join(str((inner or {}).get("text") or card.get("text") or "").split())
        if tpl and who and text:
            return tpl.format(who=who, text=text, when=card.get("when") or "")   # a send for later says when
    except Exception as e:  # noqa: BLE001
        logger.debug(f"exit_gate: the ready line unread ({e!r})")
    return _ob.question(wid, act, inner)


def _lanes_of(wid: str, act: str) -> tuple[str, ...]:
    """The lane an act leaves by when it is not the worker's stamp (`"lane"` on its manifest entry: an invitation goes
    by the calendar's own lane)."""
    from widgets import effects as _fx
    spec = (_fx._manifest(wid).get("actions") or {}).get(act)
    lane = str((spec or {}).get("lane") or "") if isinstance(spec, dict) else ""
    return (lane,) if lane else ()


def _done_already(wid: str, act: str, inner: dict, uid: str = "") -> dict | str | None:
    """Whether THIS act was already taken out, read off durable rows only: by this row (`taken`: its end state names the
    act — a relaunch after a restart reads it) or, for an act that is not a message, by another request lately
    (`elsewhere`: a message he repeats is a new message). Its end state (`done_when`, `added` read as `present`) when
    it holds (`_by`: the other task's #n); "sent" (+ " by #n") when it was taken out and its receipt is awaited; None
    otherwise, or when unreadable. Another act with the same clause, or a message before, is never this act."""
    try:
        import json
        from nucleo.circuit import spec, verify
        mine = taken(uid, wid, act, inner)
        other, num = ("", "") if mine or family(wid, act, inner) == "send" else elsewhere(uid, wid, act, inner)
        if not (mine or other):
            return None
        dw = spec.render(wid, act, inner)
        if not dw:
            return None
        dw = json.loads(json.dumps(dw).replace('"expect": "added"', '"expect": "present"'))
        if verify.check(dw) is True:
            return {**dw, "_by": num} if num else dw
        return ("sent" + (f" by {num}" if num else "")) if mine or other == "sent" else None
    except Exception as e:  # noqa: BLE001
        logger.debug(f"exit_risk: the end state of {wid}:{act} unread ({e!r})")
        return None


def act_identity(wid: str, action: str, payload: dict | None) -> str:
    """One act's identity: its card, its action and its call's own fields (never the door's `_lane`/`playbook`)."""
    from nucleo.circuit import ask_trace
    from nucleo.request import base
    call = {k: v for k, v in dict(payload or {}).items() if k != "playbook" and not str(k).startswith("_")}
    return ask_trace.terms_of({"retained": {"widget": base(wid), "action": action, "payload": call}})


def taken(uid: str, wid: str, action: str, payload: dict | None) -> bool:
    """Did THIS row already take this very act out? Its row's end state carries the act's identity (`record_end_state`,
    durable: a relaunch after a restart reads it) — the act, never only its clause, which other acts share."""
    try:
        from nucleo.circuit import spec
        mine = spec.of_task(uid) or {}
        return bool(uid) and mine.get("source") == "send" and mine.get("act") == act_identity(wid, action, payload)
    except Exception as e:  # noqa: BLE001 — unread: no prior check
        logger.debug(f"exit_risk: unread ({e!r})")
        return False


def elsewhere(uid: str, wid: str, action: str, payload: dict | None) -> tuple[str, str]:
    """Did another request of his take this very act out? `("sent", #n)` — that task is still open and FOLLOWING its
    receipt, its end state naming the act; `("landed", #n)` — it ended `done` with the act in its `landed_acts` (written
    only when its receipt landed);
    `("", "")` otherwise: a task that failed, ended unverifiable or was cancelled blocks nothing. Read off each row."""
    try:
        from nucleo import queue
        from nucleo.circuit import ledger, spec
        from nucleo.request.send_receipt import LANDED
        me = act_identity(wid, action, payload)
        rows = [r for lane in queue.view().values() for st in lane.values() for r in st] + queue.recent()
        for r in (r for r in rows if str(r.get("id")) != uid):
            rid, num = str(r.get("id")), f"#{r.get('num')}"
            if r.get("state") == queue.RUNNING and r.get("phase") == queue.FOLLOWING \
                    and (spec.of_task(rid) or {}).get("act") == me:
                return "sent", num
            if r.get("state") == "done" \
                    and any(x.get("act") == me for x in (ledger.store().artifact_get(rid, LANDED) or [])):
                return "landed", num
    except Exception as e:  # noqa: BLE001 — unread: no prior check
        logger.debug(f"exit_risk: unread ({e!r})")
    return "", ""


def base_of(wid: str) -> str:
    from nucleo.request import base
    return base(wid)


def _taken_out(rec, wid: str, act: str, inner: dict) -> str:
    """The exit door's refusal for an act already taken out (`_done_already`), or "": by this row or another task of his
    (named by its #n). That other task's act being done ends THIS task saying where; one already done leaves its own end
    state on this row (`record_end_state`), so this row is judged by it."""
    from nucleo.request import send_receipt as _sr
    uid = str(getattr(rec, "uid", "") or "")
    held = _done_already(wid, act, inner, uid)
    if isinstance(held, str):                       # taken out already: its receipt is awaited — never sent twice
        by = held.partition(" by ")[2]
        if by:                                      # another task of his is doing it: this one ends, saying where
            from nucleo import circuit
            circuit.settle(row=uid, state="cancelled", outcome=f"already being done in {by}")
        end = f"end now in one line saying it is already being done in {by}." if by else \
            "end now; the engine tells him the result."
        return (f"{wid}:{act} was ALREADY SENT by {'task ' + by if by else 'this task'} and its receipt is awaited: do "
                f"not repeat it and do not ask him about it — {end}")
    if not held:
        return ""
    by = held.pop("_by", "")
    _sr.record_end_state(uid, wid, act, inner, done_when=held)   # the row's end: the act's own
    from nucleo.workers import exit_gate
    exit_gate._emit("✅ the act's end state already holds — not asked, not run again", f"{wid}:{act}"[:200],
                    {"id": str(getattr(rec, "task_id", "")), "exit": f"{wid}:{act}"})
    return (f"{wid}:{act} is ALREADY DONE{' by task ' + by if by else ''}: its end state already holds on the card. Do "
            f"not repeat it and do not ask him about it — tell him in one line it was already done"
            f"{' in ' + by if by else ''}, and end.")
