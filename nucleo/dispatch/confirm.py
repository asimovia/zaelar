"""nucleo/dispatch/confirm.py — the pending-confirmation gate for an IRREVERSIBLE task (V2-126).

A start gate (money, irreversible, a card build, a line that was no clear request, our own offer) PARKS its errand on
a question. The question lives on the errand's ROW, through the one asker (`nucleo/circuit/asker`): the row waits
(`waiting_for=user_answer`, its `ask_id`, its `deadline`) and its `ask` artefact retains what his yes relaunches
(`retained.kind == "start"`, `retained.pending`: request, kind, context, sheet, what he added).

Every reader here asks the ROW whether a question is open and what it holds — there is no registry in this process and
no clock of its own (CRIT-T4: a question waits as long as its row's rule says, and a restart loses nothing). What
changes about a parked errand while it waits (what he adds) is written on the
row too (`_write`). His answer reaches the row through the asker's one answer door (`inline_answer.rerun` →
`rerun_start`), never through a reader here.

`dispatch.py` re-exports the public names here.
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


def _ask(task_id: str, p: dict, uid: str = "", *, row_kind: str = "") -> str:
    """The parked errand's question on its ROW, through the one consent entry (`consent_ask.ask_consent`, V2-950 P1).
    With no row yet (an offer, a gate reached outside a session) the asker opens one. The row WAITS on it and keeps
    what his yes relaunches (`retained.pending`); the turn already said it (`_deliver_confirm`), so the pulse never
    relays it again. Returns the `ask_id`, "" when no row could hold it (then nothing waits)."""
    import json
    try:
        from nucleo.circuit import asker
        from nucleo.request import consent_ask
        ctx = p.get("context") or {}
        uid = uid or asker.open_row(str(p.get("request") or ""), kind=row_kind or str(p.get("kind") or "generic"),
                                    surface=str(ctx.get("surface") or ""))
        keep = json.loads(json.dumps({k: v for k, v in p.items() if k != "question"}, default=str))
        _row, ask_id = consent_ask.ask_consent("", START, {}, str(p.get("question") or ""), row=uid,
                                               task_id=str(task_id), retained={"kind": START, "pending": keep}) \
            if uid else ("", "")
        if not ask_id:
            return ""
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
    is one of the row's two declared answers (the screen's pick, the manager's for its own question), `confirm_line()` tells the brain something is stopped so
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


def remember_offer(request: str, *, context: dict, question: str, offered: bool = True) -> str:
    """Park an errand the turn OFFERED instead of starting (V2-655) — or, `offered=False`, one HE ordered whose class
    asks before it starts (money): the same parking, asked in the turn that orders it; his yes then relaunches it
    `confirmed`, where an offer's yes relaunches it `offered` and its start gate still asks.

    Measured 2026-09-10: the model asked «shall I go over it and leave that wired?» and in the SAME second the errand
    already existed, with a worker on its way. The question was decoration over a decision already taken, and he read
    it literally: he answered, and expected his answer to decide something.

    An offer has no errand row yet: it gets one through the asker (V2-878 §4), so it waits like every parked errand —
    no wall clock, a restart keeps it, one of its declared answers decides it. Only the QUESTION differs: the model's own words,
    not `danger.confirm_question`'s formula — he has to recognise what he answered."""
    return _ask(f"offer:{int(time.time() * 1000)}", {
        "request": request, "kind": str((context or {}).get("kind") or "generic"), "trusted": True,
        "context": {k: v for k, v in dict(context or {}).items() if k != "asked"},
        "question": question, "sheet": "", **({"offered": True} if offered else {})},
        row_kind="offer" if offered else "")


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
    await _d._deliver_confirm(rec)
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


#: What a parked errand keeps of what he adds or changes while it waits: his last few sentences, each cut to a length
#: that holds one order — they travel inside the relaunched request, so they stay a short addendum, never a transcript.
REFINEMENTS_KEPT, REFINEMENT_CHARS = 5, 300


# ── what he adds ────────────────────────────────────────────────────────────────────────────────────────────────
def absorb_refinement(task_id: str, text: str) -> str:
    """Fold a repeated/refined request into the errand parked as `task_id` instead of opening a second one.
    Returns the QUESTION still waiting for him ("" when nothing was parked under that id).

    The refinement travels with the «yes»: `rerun_start` re-escalates the request WITH what he added while
    waiting, so the worker that finally runs has all of it. It is written on the row, so it survives a restart."""
    p = _find(task_id)
    if not p:
        return ""
    refs = list(p.get("refinements") or [])
    t = (text or "").strip()
    if t and t not in refs and t != p.get("request"):
        refs.append(t[:REFINEMENT_CHARS])
    _write(p, refinements=refs[-REFINEMENTS_KEPT:])
    return str(p.get("question") or "")


#: The row's artefact slot that holds what its START passed (V2-877 #2): how the gates let it through (`by`: his
#: `yes`, our `offer` he took, his sure `order`) and the verdicts it started with (its kind, its consent class). They
#: are facts of the ROW, not of one worker's context: every continuation of the same row — a relaunch, a resume by
#: id, an answer — reads them here (`confirmed`, `started_with`) instead of asking again or reading his words anew.
CONFIRMED_SLOT = "confirmed"
_KEPT = ("errand_kind", "errand_class")
WIDGET = "widget"      # …and the widget a build's row builds: the datum its playbook, its folder and its end follow


def _slot(uid: str) -> dict:
    from nucleo.circuit import ledger
    got = ledger.store().artifact_get(str(uid), CONFIRMED_SLOT) if uid else None
    return dict(got) if isinstance(got, dict) else {}


def confirmed_on_row(uid: str, by: str = "yes", **kept) -> None:
    """Record on row `uid` what its start passed. Never raises: the launch's own context still holds."""
    if not uid:
        return
    try:
        from nucleo.circuit import ledger
        was = _slot(uid)
        ledger.store().artifact_put(str(uid), CONFIRMED_SLOT, {
            **was, **kept, "at": was.get("at") or time.time(), "by": by or was.get("by", "yes" if was else "")})
    except Exception as e:  # noqa: BLE001
        logger.warning(f"confirmed_on_row: what the start passed is not on row {uid} ({e!r})")


def passed(context: dict | None) -> None:
    """The start gates let a launch through: how (`confirmed`, `offered`, a sure order) and with which verdicts is
    written on its row — the ONE writer of the fact."""
    ctx = context or {}
    from nucleo.request import kind as _ek
    by = "yes" if ctx.get("confirmed") else "offer" if ctx.get("offered") else "order" if _ek.sure_order(ctx) else ""
    kept = {k: ctx[k] for k in _KEPT if isinstance(ctx.get(k), dict)}
    kept.update({WIDGET: str(ctx[WIDGET])} if ctx.get(WIDGET) else {})
    if by or kept:
        confirmed_on_row(str(ctx.get("task_uid") or ctx.get("born_uid") or ""), by, **kept)


def started_with(uid: str) -> dict:
    """The verdicts row `uid` started with, as a continuation's context carries them; {} when unread."""
    try:
        return {k: v for k, v in _slot(uid).items() if k in _KEPT or k == WIDGET}
    except Exception as e:  # noqa: BLE001
        logger.debug(f"started_with: row {uid} unreadable ({e!r})")
        return {}


def building(wid: str) -> str:
    """The row that builds widget `wid`, or "": one row per widget — what he says about it goes to that row. A build
    still parked on its start question is that row too (the datum is in the context it waits with), and so is an
    ended one that still HOLDS a checked draft of it (`worker_api_widget.holds_draft`, INI-083 N12): his words reopen it, never a
    new row that has lost the draft."""
    if not wid:
        return ""
    try:
        from nucleo.circuit import ledger
        from nucleo.cli.worker_api_widget import holds_draft     # the widget door owns its drafts (INI-083 N12)
        from nucleo.workers.ended import UNFINISHED_KEPT_S
        waits = next((str(p["uid"]) for p in parked() if (p.get("context") or {}).get(WIDGET) == wid), "")
        rows = ledger.store().tasks_where(states=("pending", "running", "waiting"), visible_only=False)
        ended = ledger.store().tasks_where(states=("failed",), visible_only=False, newest_first=True,
                                           since=time.time() - UNFINISHED_KEPT_S)
        return waits or next((str(r["id"]) for r in rows if _slot(str(r["id"])).get(WIDGET) == wid), "") or next(
            (str(r["id"]) for r in ended if _slot(str(r["id"])).get(WIDGET) == wid and holds_draft(r)), "")
    except Exception as e:  # noqa: BLE001 — unread: the build opens its own row
        logger.debug(f"building: rows unreadable ({e!r})")
        return ""


def _by(context: dict | None) -> str:
    """How the ROW this context continues passed its start: `yes`, `offer`, `order`, or "" (unread, or no row)."""
    uid = str((context or {}).get("task_uid") or "")
    try:
        got = _slot(uid) if uid else {}
        return str(got.get("by", "yes")) if got else ""      # a row written before `by` existed held his yes
    except Exception as e:  # noqa: BLE001
        logger.debug(f"confirmed: row {uid} unreadable ({e!r}) — the gate asks")
        return ""


def confirmed(context: dict | None) -> bool:
    """Has the errand this context continues been confirmed by HIS YES? Its own `confirmed`, or its ROW's
    (`CONFIRMED_SLOT`) — what the consent gate reads (`dispatch/session.py`). Only his yes: a row that started on our
    offer or on his sure order never answered the question a money or irreversible errand asks (V2-931). An
    unreadable row asks."""
    return bool((context or {}).get("confirmed")) or _by(context) == "yes"


def ordered(context: dict | None) -> bool:
    """Did the ROW this context continues start on his word — his yes, our offer he took, his sure order? What the
    card gate reads for a continuation: the build he ordered is not asked again when its row is relaunched."""
    return _by(context) in ("yes", "offer", "order")


def _order(p: dict) -> str:
    """The parked errand's order as its worker gets it: the request, with what he added while the question waited
    (`absorb_refinement`) or the change he made to it (`amend_start`), in the order he said them."""
    request = str(p["request"])
    if p.get("refinements"):
        request = request + "\n\nWhile waiting for the OK the operator added: " + " · ".join(p["refinements"])
    return request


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
    request = _order(p)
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
    The screen's pick (`choice`, `#0` yes) or a reply that IS one of the two declared answers decides; any other
    words leave the errand parked."""
    from nucleo.request import inline_ask
    from nucleo.cli.worker_api_answer import decision
    said = decision(str(entry.get("question") or ""), text, choice, entry.get("options"))
    if said is None and entry.get("changes"):    # the manager's verdict: his words CHANGE the order (INI-090 S2)
        return amend_start(uid, entry, text)
    if said is None:                             # not a decision: the question stays open, the errand stays parked
        return {"ok": False, "row": uid, "unclear": True}
    if not inline_ask.take(str(entry.get("ask_id") or "")):
        return None
    if said != "yes":
        from nucleo import circuit
        circuit.settle(row=uid, state="cancelled", by="him", why="not_confirmed")
        return {"ok": False, "row": uid}
    _relaunch(_of(uid, str(entry.get("ask_id") or ""), entry))
    return {"ok": True, "row": uid}


CHANGED = "changed"     # what a change to a parked start leaves on its question (`acts_widget.ran`): his new order


def restate(uid: str, context: dict) -> None:
    """`start_task{amends}` named parked start `uid`: that call's verdicts and words are its context now, before the
    answer door takes his words (`amend_start` judges the start with them). Nothing for a row that is no parked start."""
    if (p := _find(uid)):
        _write(p, context={**(p.get("context") or {}), **(context or {})})


def amend_start(uid: str, entry: dict, text: str) -> dict | None:
    """His words CHANGE an errand parked on its start question (`changes`, INI-090 S2): its new order on the SAME row,
    never a refusal that says the question again, never a second row. Judged again by its class (`errand.asks_first`):
    one that asks first asks ONCE here with the new wording; any other starts `offered` (its exit gates still ask). The
    question before is closed as superseded; what he said travels with it (`refinements`)."""
    from nucleo.acts import errand
    from nucleo.circuit import ask_trace, asker
    from nucleo.request import inline_ask
    new, p, ask_id, t = "", _of(uid, str(entry.get("ask_id") or ""), entry), str(entry.get("ask_id") or ""), (text or "").strip()
    p["refinements"] = (list(p.get("refinements") or []) + ([t[:REFINEMENT_CHARS]] if t and t != p.get("request")
                                                           else []))[-REFINEMENTS_KEPT:]
    verdict = (p.get("context") or {}).get("errand_class")
    verdict = verdict if isinstance(verdict, dict) else None
    if errand.asks_first(cls := errand.class_of(verdict, _order(p)), confirmed=False, verdict=verdict):
        q = __import__("nucleo.danger", fromlist=["x"]).confirm_question(_order(p), cls=cls)
        new = _ask(p["task_id"], {**p, "question": q, "offered": False}, uid)   # his yes then starts it `confirmed`
        if not new or new == ask_id:             # no row to ask on: the question it had stays, unanswered
            return {"ok": False, "row": uid, "unclear": True}
    elif not inline_ask.take(ask_id):
        return None
    else:
        entry["decision"] = CHANGED              # on its question BEFORE the start, as a yes is (`_decided`)
        asker.keep(uid, entry)
        _relaunch({**p, "offered": True})
    ask_trace.superseded(uid, {**entry, "state": None}, {"ask_id": new or f"{ask_id}:{CHANGED}"})
    return {"ok": True, "row": uid, "amended": True}


async def _deliver_confirm(rec: "SessionRecord") -> None:
    try:
        # V2-796 — an errand waiting on his yes is a notice that must reach him: his phone when he is away.
        from nucleo.pulse import notices as _notices
        await _notices.notify("zaelar", rec.result_summary, kind="approval", key=f"approval:{rec.task_id}",
                              task_id=str(rec.task_id), speak=True, detail={"task": rec.task_id},
                              ask_id=str(getattr(rec, "start_ask", "") or ""))
    except Exception:
        pass
