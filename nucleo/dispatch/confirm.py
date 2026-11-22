"""nucleo/dispatch/confirm.py — the pending-confirmation gate for an IRREVERSIBLE task (V2-126).

A start gate (money, irreversible, a card build, a line that was no clear request, our own offer) PARKS its errand on
a question. The question lives on the errand's ROW, through the one asker (`nucleo/circuit/asker`): the row waits
(`waiting_for=user_answer`, its `ask_id`, its `deadline`) and its `ask` artefact retains what his yes relaunches
(`retained.kind == "start"`, `retained.pending`: request, kind, context, sheet, what he added, whether it was said).

Every reader here asks the ROW whether a question is open and what it holds — there is no registry in this process and
no clock of its own (CRIT-T4: a question waits as long as its row's rule says, and a restart loses nothing). What
changes about a parked errand while it waits (what he adds, the sheet it adopts, that it was said) is written on the
row too (`_write`). What an ended question leaves behind — his «no», or a wait his rule closed — is read off the rows
that ended lately (`_ended`), never a second store.

`dispatch.py` re-exports the public names here (`dispatch.confirm_line()`, `dispatch.resolve_confirm(...)`).
"""
from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from nucleo.workers.session import SessionRecord

if TYPE_CHECKING:                      # runtime import would be circular; the annotation is a string
    from nucleo.dispatch import Task

logger = logging.getLogger("zaelar.dispatch.confirm")

#: The retained kind of an errand's start question on its row (`inline_answer.rerun` routes its answer here).
START = "start"
#: How long an ENDED question is still a fact the brain is told (his «no», a wait his rule closed): long enough to
#: outlive the conversation that asked (V2-190). A window over rows that ended, never the lifetime of a question.
_EXPIRED_MEMORY_S = 900.0


# ── the rows are the truth ─────────────────────────────────────────────────────────────────────────────────────
def _of(uid: str, ask_id: str, art: dict) -> dict:
    """A parked errand as its row holds it: what his yes relaunches, plus where it waits."""
    p = dict((art.get("retained") or {}).get("pending") or {})
    p.setdefault("context", {})
    p.update(task_id=str(art.get("task_id") or uid), uid=str(uid), ask_id=str(ask_id or art.get("ask_id") or ""),
             question=str(art.get("question") or ""), ts=float(art.get("created") or 0))
    return p


def parked() -> list[dict]:
    """Every errand parked on its start question, oldest first — read from the rows that wait on it (the one asker)."""
    out = []
    try:
        from nucleo.circuit import asker
        from nucleo.cli import worker_api
        for a in worker_api.open_asks():
            art = asker.artefact(a["task_id"])
            if (art.get("retained") or {}).get("kind") == START:
                out.append(_of(a["task_id"], a["ask_id"], art))
    except Exception as e:  # noqa: BLE001 — unreadable rows: nothing is said to be parked, nothing is invented
        logger.debug(f"parked: rows unreadable ({e!r})")
    return out


def _find(task_id: str) -> dict | None:
    """The parked errand `task_id` names — its dispatch key or its row id."""
    tid = str(task_id or "")
    return next((p for p in parked() if tid in (p["task_id"], p["uid"])), None) if tid else None


def _write(p: dict, **fields) -> None:
    """What changes about a parked errand while it waits is written on its row's question, never beside it."""
    from nucleo.circuit import asker
    art = asker.artefact(p["uid"])
    art.setdefault("retained", {}).setdefault("pending", {}).update(fields)
    asker.keep(p["uid"], art)
    p.update(fields)


def _ended(now: float) -> list[dict]:
    """The start questions whose rows ENDED unconfirmed within `_EXPIRED_MEMORY_S`, newest first:
    `{request, declined, at}` — his «no» (`declined` on the question), or a wait his rule closed (`waits.EXPIRED`).
    A newer question about the same errand makes an older ending no longer the fact about it."""
    try:
        from nucleo.circuit import asker, ledger, waits
        from nucleo.matching import same_errand
        st = ledger.store()
        rows = st.tasks_where(states=st.LIVE_STATES + st.DONE_STATES, visible_only=False, newest_first=True,
                              since=now - _EXPIRED_MEMORY_S, limit=50)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"ended: rows unreadable ({e!r})")
        return []
    asks = []
    for r in rows:
        art = asker.artefact(str(r.get("id") or ""))
        if (art.get("retained") or {}).get("kind") == START:
            asks.append((r, art, str(((art.get("retained") or {}).get("pending") or {}).get("request") or "")))
    out = []
    for r, art, req in asks:
        declined = bool(art.get("declined"))
        if r.get("state") != "cancelled" or not (declined or str(r.get("outcome") or "").startswith(waits.EXPIRED)):
            continue
        if any(o is not art and float(o.get("created") or 0) > float(art.get("created") or 0) and same_errand(oq, req)
               for _r, o, oq in asks):
            continue
        out.append({"request": req, "declined": declined, "at": float(r.get("finished_at") or 0)})
    return out


def _ask(task_id: str, p: dict, uid: str = "", *, row_kind: str = "") -> str:
    """The parked errand's question on its ROW, through the one asker (V2-857 P0-1) — the ONE writer of a start
    question. With no row yet (an offer, a gate reached outside a session) the asker opens one. The row WAITS on it and
    keeps what his yes relaunches; the turn already said it (`_deliver_confirm`), so the pulse never relays it again.
    Returns the `ask_id`, "" when no row could hold it (then nothing waits: a question only in memory is no question)."""
    import json
    try:
        from nucleo.circuit import asker
        from observability import identity
        from nucleo.runtime_ids import boot_id, next_seq
        ctx = p.get("context") or {}
        uid = uid or asker.open_row(str(p.get("request") or ""), kind=row_kind or str(p.get("kind") or "generic"),
                                    surface=str(ctx.get("surface") or ""))
        if not uid:
            return ""
        # One id per ASK, never per row (V2-877 #2): a re-ask under the row's old id was a spent question — his
        # every later yes was «bound» and refused, and the row waited a week. Unique across restarts (`boot_id`).
        ask_id = f"{uid}-start-{boot_id()}-{next_seq('confirm.start')}"
        keep = json.loads(json.dumps({k: v for k, v in p.items() if k != "question"}, default=str))
        entry = {"ask_id": ask_id, "corr_id": ask_id, "uid": uid, "task_id": str(task_id), "inline": True,
                 "consent": "ask_consent", "question": str(p.get("question") or ""), "answer": "", "result": None,
                 "session": identity.session_id(), "said": True, "retained": {"kind": START, "pending": keep}}
        from nucleo.request.consent_ask import yes_no
        entry["candidates"] = entry["options"] = yes_no()   # the two DECLARED answers the brief picks (`#0` is yes)
        asker.ask(uid, entry, bus_id=str(task_id))
        # The notice that SAID it (`_deliver_confirm`, keyed before the ask existed) is the question's: once it is
        # answered the notice settles instead of being painted on the next screen (V2-877 #2 N2).
        from nucleo.pulse import notice_ask as _notice_ask
        _notice_ask.bind_ask(f"approval:{task_id}", ask_id)
        return ask_id
    except Exception as e:  # noqa: BLE001
        logger.warning(f"confirm: the parked errand's question is not on its row ({e!r})")
        return ""


# ── the gates park ─────────────────────────────────────────────────────────────────────────────────────────────
def remember_confirm(task_id: str, request: str, task: "Task", *, sheet: str = "", cls: str = "", uid: str = "") -> str:
    """Park the errand on the question the gate asks, so a later «si» has somewhere to go — on row `uid`.

    …AND the SHEET it had already opened (V2-508). The gate parks the errand and pops its record, but the
    sheet is on the operator's screen by then: `run_listener` opens it at the moment of the errand, on
    purpose, so nobody stares at a blank canvas. Without carrying it, the «si» relaunches through the normal
    door with no sheet in its context, mints a SECOND box beside the first, and leaves the first one empty
    for good — measured 2026-08-30 (`cheapest-monitor__us`, `results::101c0f-1` abandoned, `-2` filled).

    A CONFIRMED ERRAND IS A CONTINUATION, exactly like the provider relay and the context handoff that
    `_sheet_open` already inherits for: same errand, same request, and the operator is already looking at
    its box. Returns the `ask_id`."""
    from nucleo import danger as _danger
    return _ask(task_id, {
        "request": request, "kind": (task.kind or "generic"), "trusted": bool(task.trusted),
        "context": dict(task.context or {}), "question": _danger.confirm_question(request, cls=cls),
        "sheet": str(sheet or "")}, uid)


def remember_code_change(task_id: str, request: str, task: "Task", *, sheet: str = "", question: str = "",
                         uid: str = "") -> str:
    """Park an errand that would BUILD OR REWRITE one of his cards, and keep the question (V2-757).

    Same question on its row as the irreversible gate on purpose — it already solves everything hard here: the yes/no
    is the brief's pick over the row's two declared answers, `confirm_line()` tells the brain something is stopped so
    it cannot narrate progress, and `resolve_confirm` relaunches through the SAME door with `confirmed` set. What
    differs is the SENTENCE and what the brain is told about it: building a card is not a dangerous act, it is an
    expensive and visible one, and calling it «irreversible» to his face would make him answer a different question.
    """
    from nucleo.request import kind as _ek
    change = _ek.code_change((task.context or {}).get("errand_kind"))
    return _ask(task_id, {
        "request": request, "kind": (task.kind or "code"), "trusted": bool(task.trusted),
        "context": dict(task.context or {}), "question": question or _ek.code_change_question(request, change),
        "sheet": str(sheet or ""), "code_change": change or "modify"}, uid)


def remember_offer(request: str, *, context: dict, question: str) -> str:
    """Park an errand the turn OFFERED instead of starting (V2-655).

    Measured 2026-09-10: the model asked «shall I go over it and leave that wired?» and in the SAME second the errand
    already existed, with a worker on its way. The question was decoration over a decision already taken, and he read
    it literally: he answered, and expected his answer to decide something.

    An offer has no errand row yet: it gets one through the asker (V2-878 §4), so it waits like every parked errand —
    no wall clock, a restart keeps it, the brief's pick answers it. Only the QUESTION differs: the model's own words,
    not `danger.confirm_question`'s formula — he has to recognise what he answered."""
    return _ask(f"offer:{int(time.time() * 1000)}", {
        "request": request, "kind": str((context or {}).get("kind") or "generic"), "trusted": True,
        "context": {k: v for k, v in dict(context or {}).items() if k != "asked"},
        "question": question, "sheet": "", "offered": True}, row_kind="offer")


def remember_unlicensed(task_id: str, request: str, task: "Task", *, question: str, sheet: str = "",
                        uid: str = "") -> str:
    """Park an errand started from a line that was not a clear request to the agent, and keep the question
    (V2-812 T-03). Same question on its row as the other gates — the yes/no, the brain's line («nothing started»)
    and the relaunch with `confirmed` are all theirs; it is marked `offered` because what he is asked is whether HE
    wants it, not whether it is safe."""
    return _ask(task_id, {
        "request": request, "kind": (task.kind or "generic"), "trusted": bool(task.trusted),
        "context": dict(task.context or {}), "question": question, "sheet": str(sheet or ""),
        "offered": True, "unlicensed": True}, uid)


def unlicensed_question(request: str) -> str:
    """The sentence he hears when an errand would start from a line that was not clearly his request to us —
    in HIS language, like every gate's question (V2-682)."""
    t = (request or "").strip()
    short = (t[:120] + "…") if len(t) > 120 else t
    from i18n import langs as _lg
    return _lg.current_language().errand_unaddressed_confirm.format(what=short)


async def park(key: str, rec, remember) -> None:
    """A start gate parks its errand: the question is ON ITS ROW before it is said (V2-931). It used to be spoken first
    and made durable after — and the voice waits for him to stop talking: 45 s measured (2026-11-17), during which
    his «don't change anything» found no open question and reached nothing. From the instant the gate decides to ask,
    his answer has somewhere to go; no window, no timer. `remember(uid)` writes the question on the record's row."""
    from nucleo import dispatch as _d
    rec.start_ask = remember(str(getattr(rec, "uid", "") or ""))     # the row waits on the question (V2-857 P0-1)
    _d.sync_state()
    if await _d._deliver_confirm(rec) and (p := _find(key)) is not None:
        _write(p, asked=True)                     # it reached his ears: never owed to the next reply
    _d._SESSIONS.pop(key, None)
    _d.sync_state()


async def unlicensed_gate(task: "Task", key: str, req: str, *, wait_s: float = 2.5) -> bool:
    """THE door a worker starts through asks the ONE consent rule whether the line behind it licensed it
    (V2-812 T-03). True when the errand was parked on a question; False when it may run.

    Measured in a car (session e52cd845): «Eso es.», said into an open window after a sentence that both stated
    something and offered to resume a failed booking, resumed it — a 144 s worker on the restaurant's website.
    The line was addressed; it was not a request. Every worker passes here — a commission from the model, a
    backstop's errand, a resumed row — so the rule is not one each caller has to remember.

    A confirmed relaunch is HIS yes to this very question: it licenses the line, so the worker's own later acts
    (a commit click, a reply) read a licensed trace instead of asking again."""
    from nucleo import consent
    from nucleo import dispatch as _d
    ctx = task.context or {}
    trace = str(ctx.get("trace") or "")
    if not trace or _d._dev_worker_params(ctx):     # the cluster dev worker brings its own authorisation
        return False
    if str(ctx.get("playbook") or "") == "message":  # a send asks ONCE, at its exit door, with the message written:
        return False                                 # a second question at its start is the same act asked twice
    try:
        from voice import attention as _attn
    except Exception as e:  # noqa: BLE001 — no voice layer: no line behind this errand, nothing to ask about
        logger.debug(f"unlicensed_gate: no attention layer ({e!r}) — the errand runs")
        return False
    if bool(ctx.get("confirmed") or ctx.get("offered")):
        _attn.grant_line(trace)
        return False
    lic = await _attn.wait_licence(trace, timeout_s=wait_s)
    verdict = consent.decide(level="standard", policy_key="errand.start", licensed=lic)
    if not verdict.get("unlicensed"):
        return False
    logger.info(f"dispatch: task {key} PARKED — its line was not a clear request: {req[:80]}")
    rec = _d._SESSIONS.get(key)
    question = unlicensed_question(req)
    if rec:
        rec.status = "done"
        rec.result_summary = question
        _sheet = _d.sheet_of(rec)
        await park(key, rec, lambda uid: remember_unlicensed(key, req, task, question=question, sheet=_sheet, uid=uid))
    else:
        remember_unlicensed(key, req, task, question=question)
    return True


# ── the readers ────────────────────────────────────────────────────────────────────────────────────────────────
def parked_errands() -> list[tuple[str, str]]:
    """(task_id, request) of every errand PARKED on a question — the same shape `dispatch._live_errands()` hands
    the dedup, because a parked errand has to be VISIBLE to it (2026-09-29, session 81095d8d).

    The gate pops the session record when it parks (`_run_session` sets `done` and drops it from `_SESSIONS`),
    so the dedup — which only compares against `queued|running` — saw `live: 0` every time the operator
    repeated himself. A task that is waiting on him is not dead, and the dedup has to see it as what it is: the
    errand he is still talking about."""
    return [(p["task_id"], str(p.get("request") or "")) for p in parked()]


def absorb_refinement(task_id: str, text: str) -> str:
    """Fold a repeated/refined request into the errand parked as `task_id` instead of opening a second one.
    Returns the QUESTION still waiting for him ("" when nothing was parked under that id).

    The refinement travels with the «yes»: `resolve_confirm` re-escalates the request WITH what he added while
    waiting, so the worker that finally runs has all of it. It is written on the row, so it survives a restart."""
    p = _find(task_id)
    if not p:
        return ""
    refs = list(p.get("refinements") or [])
    t = (text or "").strip()
    if t and t not in refs and t != p.get("request"):
        refs.append(t[:300])
    _write(p, refinements=refs[-5:])
    return str(p.get("question") or "")


def adopt_sheet(task_id: str, sheet: str) -> str:
    """The parked errand `task_id` takes `sheet` when it has none, so his «yes» relaunches it there (V2-843 S3).
    Returns the errand's sheet after the call ("" when nothing is parked under that id)."""
    p = _find(task_id)
    if not p:
        return ""
    if not str(p.get("sheet") or "").strip() and str(sheet or "").strip():
        _write(p, sheet=str(sheet).strip())
    return str(p.get("sheet") or "")


def pending_confirm(task_id: str = "") -> dict | None:
    """The confirmation `task_id` names (the reply named it), else the ONLY one waiting; None otherwise. With several
    waiting and none named, which one his reply answers is the brief's binding verdict over their rows (V2-878 §4) —
    «the most recent wins» answered a question he was not answering."""
    if task_id and (p := _find(task_id)) is not None:
        return p
    waiting = parked()
    return waiting[0] if len(waiting) == 1 else None


def _newest() -> dict | None:
    """The question asked last, for the brain's LINE only — saying what waits is not answering it."""
    waiting = parked()
    return max(waiting, key=lambda p: p["ts"]) if waiting else None


def confirm_line() -> str:
    """Line for the FlashBrain's live state. Without it the brain has NO idea a task is parked waiting on the
    operator — which is precisely how a gated task turned into narrated progress."""
    p = _newest()
    if not p:
        # V2-190: nothing waiting — but maybe something that ENDED unanswered or refused, and that is not nothing.
        ended = _ended(time.time())
        if not ended:
            return ""
        _e = ended[0]
        if _e["declined"]:
            return (f"UNA TAREA QUE LE PREGUNTASTE QUEDÓ DESCARTADA porque leí un NO en su respuesta: "
                    f"«{_e['request'][:120]}». NUNCA EMPEZÓ y no está en marcha: no le des otra "
                    f"causa (ningún reinicio, ningún fallo). Si pregunta por ella, dile que la di por descartada "
                    f"y ofrece hacerla ahora.")
        return (f"UNA CONFIRMACIÓN QUE LE PEDISTE CADUCÓ SIN RESPUESTA: «{_e['request'][:120]}». "
                f"Esa tarea NUNCA EMPEZÓ y no va a empezar sola — no digas que sigue en marcha ni que esperas "
                f"novedades suyas. Si sale a colación, dilo y ofrece retomarla desde cero.")
    # A money class is said here too (V2-129): he already heard «nothing is charged without the amount», and the
    # next turn must not contradict that promise. The class is the model's verdict the errand carries, never words.
    money = (" MUEVE DINERO: le prometiste decirle el importe exacto ANTES de cobrar nada, así que ni lo pagues"
             " ni digas que está pagado hasta haber mirado la cifra y habértela confirmado él."
             if ((p.get("context") or {}).get("errand_class") or {}).get("choice") == "moves_money" else "")
    request = str(p.get("request") or "")
    if p.get("code_change"):
        # V2-757 — not «irreversible»: a card being built or rewritten is expensive and visible, not
        # dangerous, and the brain must not dress the question up as a warning. What it MUST not do is
        # say it is under way: measured in session f84f91ef, the turn answered «lo dejo estar y sigo con
        # los ajustes del widget» while nothing of his had been touched.
        _what = ("CONSTRUIR un widget nuevo" if p["code_change"] == "create"
                 else "MODIFICAR un widget suyo")
        return (f"LE HAS PREGUNTADO SI {_what} y AÚN NO ha contestado: «{request[:120]}». No has "
                f"tocado NI UNA LÍNEA de ese widget, así que no digas que estás con ello ni que va en "
                f"marcha. Si dice que SÍ, arranca; si dice que NO, olvídalo y confírmaselo.")
    if p.get("offered"):
        # V2-655: not an irreversible act, something YOU offered to do. Calling an ordinary offer «irreversible»
        # scares him for no reason and makes him answer a different question.
        return (f"TE OFRECISTE A HACER ESTO y él AÚN NO ha contestado: «{request[:120]}». No has empezado "
                f"nada, así que no digas que está en marcha. Si dice que SÍ, arranca; si dice que NO, olvídalo.")
    return (f"CONFIRMACIÓN PENDIENTE de una acción IRREVERSIBLE: «{request[:120]}».{money} Le preguntaste al "
            f"operador y AÚN NO ha contestado, así que la tarea está PARADA y no ha empezado nada — no digas "
            f"que está en marcha. Si dice que SÍ, arranca; si dice que NO, olvídalo y confírmaselo. Si vuelve a "
            f"pedir LO MISMO con otras palabras, es ESTA tarea: no la escales otra vez, repítele la pregunta en "
            f"una frase.")


def _declined(uid: str) -> None:
    """His «no» is a fact of the question on its row: the brain's line reads it there after the row ended."""
    from nucleo.circuit import asker
    art = asker.artefact(uid)
    if art:
        asker.keep(uid, {**art, "declined": True})
    from nucleo import circuit
    circuit.settle(row=uid, state="cancelled", outcome="he did not confirm it")


def resolve_confirm(ok: bool, task_id: str = "") -> dict | None:
    """Answer the pending confirmation (`task_id`'s when given, else the only one). `True` re-dispatches the SAME
    request with `confirmed` set (the gate lets it through this time); `False` drops it. Returns what was resolved,
    or None if nothing was pending. One act per answer (`inline_ask.take`), whichever reader got it first."""
    p = pending_confirm(task_id)
    if not p:
        return None
    from nucleo.request import inline_ask
    if not inline_ask.take(str(p["ask_id"])):
        return {**p, "ok": ok}                  # the durable ask's own answer already acted on it
    if not ok:
        _declined(p["uid"])
        return {**p, "ok": False}
    # Relaunched through the SAME door as any escalation (`escalate.requested` → `run_listener`), never a shortcut:
    # the trace, the dedup and the task record are kept. The only difference is `confirmed`, which the gate reads.
    return {**_relaunch(p), "ok": True}


#: The row's artefact slot that holds HIS yes to the errand's start (V2-877 #2). The confirmation is a fact of the ROW,
#: not a flag of one worker's context: every relaunch of the same row — a stall restart, a provider or context relay,
#: a resume by id — continues the errand he already confirmed, and the gate reads it here instead of asking again.
CONFIRMED_SLOT = "confirmed"


def confirmed_on_row(uid: str) -> None:
    """Record on row `uid` that he confirmed its start. Never raises: the relaunch's own `confirmed` still holds."""
    if not uid:
        return
    try:
        from nucleo.circuit import ledger
        ledger.store().artifact_put(str(uid), CONFIRMED_SLOT, {"at": time.time()})
    except Exception as e:  # noqa: BLE001
        logger.warning(f"confirmed_on_row: his yes is not on row {uid} ({e!r})")


def passed(context: dict | None) -> None:
    """The start gates let a launch through on HIS yes (`confirmed`): written on its row — the ONE writer of the fact."""
    if (context or {}).get("confirmed"):
        confirmed_on_row(str((context or {}).get("task_uid") or ""))


def confirmed(context: dict | None) -> bool:
    """Has the errand this context continues already been confirmed? Its own `confirmed`, or its ROW's
    (`CONFIRMED_SLOT`) — the one reading both start gates (`dispatch/session.py`) make. An unreadable row asks."""
    ctx = context or {}
    if ctx.get("confirmed"):
        return True
    uid = str(ctx.get("task_uid") or "")
    if not uid:
        return False
    try:
        from nucleo.circuit import ledger
        return bool(ledger.store().artifact_get(uid, CONFIRMED_SLOT))
    except Exception as e:  # noqa: BLE001
        logger.debug(f"confirmed: row {uid} unreadable ({e!r}) — the gate asks")
        return False


def _relaunch(p: dict) -> dict:
    """His yes to a parked errand: the SAME request through the same door, `confirmed`, on its OWN row (V2-857 P0-1:
    the row was kept and waited on his answer, so «how is it going?» and a restart both find it). The gate it crosses
    writes the yes on the row (`confirmed_on_row`), so no later relay of it asks him again (V2-877 #2)."""
    # His yes to OUR offer («shall I look for it?») is his order to do it — never his yes to the question a money or
    # irreversible errand asks before it starts: an offer relaunches `offered`, and that gate still asks (V2-931).
    ctx = {**p["context"], ("offered" if p.get("offered") else "confirmed"): True, "kind": p["kind"]}
    if p.get("uid"):
        ctx["task_uid"] = str(p["uid"])
        try:
            from nucleo.circuit import ledger
            ledger.resumed(str(p["uid"]))
        except Exception as e:  # noqa: BLE001
            logger.debug(f"relaunch: the row's wait not ended ({e!r})")
    request = str(p["request"])
    if p.get("refinements"):
        # What he added while the question waited goes WITH the errand — see `absorb_refinement`.
        request = request + "\n\nWhile waiting for the OK the operator added: " + " · ".join(p["refinements"])
    # La HOJA of the errand viaja with the «si». `_sheet_open` already sabe heredarla (compara contra the that le tocaria
    # a ESTE task_id: if the that trae no deriva of el, es of su predecesor and no is estrena). Sin this linea the
    # confirmado opens caja new al lado of the that the operator already has delante.
    if p.get("sheet"):
        ctx["sheet"] = str(p["sheet"])
    try:
        from nucleo.acts import errand as _esc
        _esc.escalate_to_slowbrain(request, context=ctx)
    except Exception:
        logger.warning("resolve_confirm: the confirmed errand could not be relaunched")
    return p




def rerun_start(uid: str, entry: dict, text: str, choice: int | None = None):
    """The durable ask's answer for a parked errand (`inline_ask.rerun`): yes relaunches it on its row, anything else
    ends the row as not confirmed. One act per answer (`inline_ask.take`), whichever reader got the answer first.
    The brief's pick among the declared answers (`choice`, `#0` yes) decides; his words are read only with no pick."""
    from nucleo.request import inline_ask
    from nucleo.cli.worker_api_answer import decision
    said = decision(str(entry.get("question") or ""), text, choice, entry.get("options"))
    if said is None:                             # not a decision: the question stays open, the errand stays parked
        return {"ok": False, "row": uid, "unclear": True}
    if not inline_ask.take(str(entry.get("ask_id") or "")):
        return None
    if said != "yes":
        _declined(uid)
        return {"ok": False, "row": uid}
    _relaunch(_of(uid, str(entry.get("ask_id") or ""), entry))
    return {"ok": True, "row": uid}


async def _deliver_confirm(rec: "SessionRecord") -> bool:
    """Say the gate's question; True when it was SPOKEN to him (`proactive.notify`'s own answer)."""
    try:
        # V2-796 — an errand waiting on his yes is a notice that must reach him: his phone when he is away.
        from nucleo.pulse import notices as _notices
        _res = await _notices.notify("zaelar", rec.result_summary, kind="approval", key=f"approval:{rec.task_id}",
                                     task_id=str(rec.task_id), speak=True, detail={"task": rec.task_id},
                                     ask_id=str(getattr(rec, "start_ask", "") or ""))
        return "voice" in str(_res.get("channel") or "")
    except Exception:
        return False


def owed_question(spoken: str) -> str:
    """The question of an errand parked on him that nobody has SAID yet, or "" — given once, for a reply that does
    not already name that errand (three-tasks-at-once EN, 2026-10-15). With no live speaker the gate's question
    falls back to a note, and the reply that should carry it said only the car's refinement: the game sat parked
    on «build you a new card?» that he never heard, and «make that one jump higher» went to the car report."""
    from nucleo.errands import named as _ne
    for p in parked():
        if p.get("asked") or not p.get("question"):
            continue
        _write(p, asked=True)             # said now — by this reply's own words, or by the line returned
        return "" if _ne.named(spoken or "", [{"request": p.get("request") or ""}]) else str(p["question"])
    return ""
