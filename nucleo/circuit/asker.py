"""nucleo/circuit/asker.py — THE asker: a task's question is durable, whoever asks it (V2-851 §3/§3a).

One function for both paths that ask him something on a task's behalf: a worker through the bridge
(`nucleo/cli/worker_api_asks._register_ask`) and a door that answered an inline act with a consent ASK
(`nucleo/request/inline_ask`). `ask()` keeps the question and the act it retains on the task's artefact slot `ask`,
makes the row WAIT (`ledger.waiting`, `waiting_for=user_answer`, `ask_id`, `ask`) and emits `worker.ask`, whose bus
subscriber below is the observer's `ask` event — the question on screen. The row and its artefact are the truth; a
restart loses nothing.

Who answers is never decided here: a screen answer carries its `ask_id`, a spoken one reaches its row by the model's `task_say(#n)`
(`nucleo/switchboard`), and the answering lives in `nucleo/cli/worker_api_answer`.
"""
from __future__ import annotations

import time

from loguru import logger

#: The task artefact slot that holds the open question and the act it retains.
ASK_SLOT = "ask"
#: The task artefact slot that keeps every question of the row he answered, by its `ask_id` (INI-083 N6).
ANSWERED_SLOT = "answered"
#: The observer kind of a question on screen: {task_id, ask_id, text, session, options?, among?}.
EV_ASK = "ask"


def _note(e: BaseException) -> None:
    """A step of the ask path that failed is said (debug), never swallowed: the row stays the truth either way."""
    import sys
    logger.debug(f"asker: {sys._getframe(1).f_code.co_name} — {type(e).__name__}: {e}")


def artefact(uid: str) -> dict:
    """The question's artefact on row `uid` ({} when there is none)."""
    if not uid:
        return {}
    try:
        from nucleo.circuit import ledger
        got = ledger.store().artifact_get(uid, ASK_SLOT)
        return got if isinstance(got, dict) else {}
    except Exception as e:  # noqa: BLE001
        _note(e)
        return {}


def keep(uid: str, entry: dict) -> None:
    """The row's question as it stands; one he ANSWERED is also filed on the row's record (`answered`), which a later
    question never overwrites."""
    if not uid:
        return
    try:
        from nucleo.circuit import ledger
        ledger.store().artifact_put(uid, ASK_SLOT, entry)
        aid, said_ = str(entry.get("ask_id") or ""), str(entry.get("answer") or "").strip()
        if entry.get("state") == "answered" and aid and said_:
            filed = answered(uid)
            filed[aid] = {"question": str(entry.get("question") or ""), "answer": said_, "at": time.time(),
                          "decides": str(entry.get("decides") or ""), "declined": bool(entry.get("declined")),
                          "changes": bool(entry.get("changes"))}     # the door took his words as a CHANGE (N6-b)
            ledger.store().artifact_put(uid, ANSWERED_SLOT, filed)
    except Exception as e:  # noqa: BLE001
        _note(e)


def answered(uid: str) -> dict:
    """Every question of row `uid` he answered, by its `ask_id`: {question, answer, at}. {} when none (or no row)."""
    if not uid:
        return {}
    try:
        from nucleo.circuit import ledger
        got = ledger.store().artifact_get(uid, ANSWERED_SLOT)
        return dict(got) if isinstance(got, dict) else {}
    except Exception as e:  # noqa: BLE001
        _note(e)
        return {}


def event_of(entry) -> str:
    """The event type of the act a question holds (`messaging.send_new@whatsapp`): read once when it is asked and
    kept on its entry, for the rules that are read by it (how long it waits). "" when it holds none."""
    held = (entry or {}).get("retained") or {}
    try:
        from nucleo import on_his_behalf as _ob
        from nucleo.workers import exit_risk
        wid, act, inner = _ob._resolve(held.get("payload") or {}) if held.get("action") == "widget_data" else (
            str(held.get("widget") or ""), str(held.get("action") or ""), held.get("payload") or {})
        return exit_risk.klass(wid, act, inner) if wid and act else ""
    except Exception as e:  # noqa: BLE001 — unread: the global rules stand
        _note(e)
        return ""


def said(uid: str, ask_id: str) -> None:
    """Question `ask_id` of row `uid` was SAID to him: the mark every mouth that says a question writes, on its durable
    entry — it sounds once, a restart never repeats it, and one nobody answered never stands in front of a later one."""
    entry = artefact(uid)
    if entry and str(entry.get("ask_id") or "") == str(ask_id or "") and not entry.get("said"):
        keep(uid, {**entry, "said": True})


#: What a durable question IS (V2-886 D1): `consent` — an act waits for his yes (a card with ✕, the only kind drawn);
#: `clarify` — a fact or a choice the work needs; it waits on the row the same way but is DIALOGUE, said in the
#: conversation, never a card (operator, 2026-11-11: «a clarification is part of the dialogue, not a card»).
KIND_CONSENT, KIND_CLARIFY = "consent", "clarify"


def kind_of(entry) -> str:
    """The kind of a question, from what its producer already declared — never from its wording. A door's verdict
    (`consent`: `ask_consent` vs `ask_fact`/`ask_which`) decides; a worker's held act (anything but `ask_user`, with
    the act retained for his yes) is consent; everything else (a worker's own question, a reminder, a missing slot)
    is clarify."""
    e = entry if isinstance(entry, dict) else {}
    if str(e.get("kind") or "") in (KIND_CONSENT, KIND_CLARIFY):
        return str(e["kind"])
    if e.get("consent"):
        return KIND_CONSENT if str(e["consent"]) == "ask_consent" else KIND_CLARIFY
    if not e.get("inline") and str(e.get("action") or "ask_user") != "ask_user" and e.get("retained"):
        return KIND_CONSENT
    return KIND_CLARIFY


def _row(task_id) -> dict:
    try:
        from nucleo.circuit import ledger
        return (ledger.store().task_get(str(task_id or "").strip()) if task_id else None) or {}
    except Exception as e:  # noqa: BLE001
        _note(e)
        return {}


def title_of(task_id) -> str:
    """The card's heading (V2-886 D5): the row's title, else its goal — every row, inline ones too, which the live
    board hides (the screen used to fall back to «a process»). "" when the row is unknown."""
    row = _row(task_id)
    return str(row.get("title") or row.get("goal") or "").strip()[:120]


def trace_of(task_id) -> str:
    """Where the card sits (V2-886 D6): the trace of the turn that opened its row — the chat puts the question under
    that turn's lines. "" when the row has none (the card stays at the foot of the chat)."""
    return str(_row(task_id).get("trace_id") or "")


#: A question that wants WORDS from him declares it (`reply: "text"`): only then does the screen draw a field beside
#: its buttons. A consent question declares its two answers (`consent_ask.yes_no`) and is answered by them alone.
REPLY_TEXT = "text"


def emit_ask(*, task_id: str, ask_id: str, text: str, session: str = "", options=None, among=None,
             kind: str = KIND_CLARIFY, reply: str = "") -> None:
    """The `ask` event the screen reads. `options` only when the asker declared them, `among` only for ASK_WHICH,
    `reply` only when the question asks for words (`REPLY_TEXT`)."""
    extra = {"task_id": str(task_id or ""), "ask_id": str(ask_id or ""), "text": str(text or ""),
             "session": str(session or ""), "title": title_of(task_id),
             "trace": trace_of(task_id),
             "ask_kind": kind if kind in (KIND_CONSENT, KIND_CLARIFY) else KIND_CLARIFY}
    if options:
        extra["options"] = [str(o) for o in options]
    if among:
        extra["among"] = [str(t) for t in among]
    if reply == REPLY_TEXT:
        extra["reply"] = REPLY_TEXT
    try:
        from voice import observer
        observer.emit(EV_ASK, "❓ ask", text=str(text or "")[:400], role="system", extra=extra)
    except Exception as e:  # noqa: BLE001
        _note(e)


def _on_bus(ev: dict) -> None:
    """The `worker.ask` and `task.ended` subscriber (a bus sink: synchronous, survives no `bus.reset`, so it is re-armed
    per ask and at the boot's re-show)."""
    if not isinstance(ev, dict) or ev.get("topic") not in ("worker.ask", "task.ended"):
        return
    p = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
    if ev.get("topic") == "task.ended":            # a row that ended closes its open question (V2-950 E1)
        return __import__("nucleo.circuit.waits", fromlist=["x"]).closed(str(p.get("task_id") or ""))
    emit_ask(task_id=p.get("task_id") or "", ask_id=p.get("ask_id") or p.get("corr_id") or "",
             text=p.get("question") or "", session=p.get("session") or "", options=p.get("options"),
             kind=str(p.get("kind") or KIND_CLARIFY), reply=str(p.get("reply") or ""))


def _subscribe() -> None:
    try:
        import bus
        bus.add_sink(_on_bus)          # idempotent
    except Exception as e:  # noqa: BLE001
        _note(e)


def open_row(goal: str, *, kind: str, surface: str = "", origin: str = "voz", visible: bool = True) -> str:
    """A row for a question that belongs to no request of this turn — asked from a card's endpoint, a gate with no turn
    in scope, or a scheduled notice (V2-878 §4). Without it the question lived only in this process's memory and a
    restart, or a suspension's wall clock, ended it. Returns the row id, "" when the store cannot write."""
    try:
        from nucleo.circuit import ledger
        from nucleo.runtime_ids import boot_id, next_seq
        uid = f"{boot_id()}-a{next_seq('asker.row')}"
        now = int(time.time())
        text = " ".join(str(goal or "").split())
        ledger.store().task_put({"id": uid, "title": text[:80], "goal": text, "kind": kind, "mode": "now",
                                 "state": "running", "visible": visible, "origin": origin, "surface": surface,
                                 "created_at": now, "started_at": now})
        return uid
    except Exception as e:  # noqa: BLE001
        _note(e)
        return ""


def row_waits(uid: str, ask_id: str) -> bool:
    """Does row `uid` still wait on question `ask_id`? What a process's in-memory index of questions asks before it
    believes itself (V2-878 §4): the row is the truth — a row that moved on (answered on the screen, ended by its own
    `deadline`) no longer waits. A row it cannot read, or cannot find, waits (never a silent loss)."""
    if not uid or not ask_id:
        return False
    try:
        from nucleo.circuit import ledger
        row = ledger.store().task_get(uid)
    except Exception as e:  # noqa: BLE001
        _note(e)
        return True
    return row is None or (row.get("state") == "waiting" and str(row.get("ask_id") or "") == str(ask_id))


def same_question(old: dict | None, new: dict | None) -> bool:
    """Is `new` the question `old` already asks, still unanswered — the same words over the same act and terms? A
    worker that calls the same held act twice asks ONCE (2026-11-24, his engine: the second ask voided the first, the
    one he heard, so his «sí» was refused as an answer to a question «that came after it» and the group was never
    created)."""
    old, new = old or {}, new or {}
    from nucleo.circuit import ask_trace
    return (bool(old.get("ask_id")) and old.get("state") in (None, "pending")
            and " ".join(str(old.get("question") or "").split()) == " ".join(str(new.get("question") or "").split())
            and ask_trace.terms_of(old) == ask_trace.terms_of(new)
            and str(old.get("action") or "") == str(new.get("action") or ""))


def ask(uid: str, entry: dict, *, bus_id: str = "") -> str:
    """Record the question `entry` ({ask_id, question, retained, options, session, …}) on row `uid`: the artefact
    keeps it, the row waits for his answer, and the question goes on screen. Returns its `ask_id` — the one already
    open when `entry` asks the same thing again (`same_question`): nothing new is kept, said or drawn."""
    prev = artefact(uid)
    if uid and same_question(prev, entry) and row_waits(uid, str(prev.get("ask_id") or "")):
        try:
            from voice import observer
            observer.emit(EV_ASK, "❓ ask repeated — the open one stands", text=str(entry.get("question") or "")[:400],
                          role="system", extra={"cat": "worker", "task_id": uid, "ask_id": str(prev["ask_id"]),
                                                "repeat_of": str(entry.get("ask_id") or ""), "repeated": True})
        except Exception as e:  # noqa: BLE001
            _note(e)
        return str(prev["ask_id"])
    if kind_of(entry) == KIND_CONSENT and not [o for o in (entry.get("options") or []) if str(o or "").strip()]:
        from nucleo.request.consent_ask import yes_no      # a consent question is answered by its yes or its no
        entry["options"] = yes_no()
    ask_id = str(entry.get("ask_id") or "")
    entry.setdefault("created", time.time())
    entry.setdefault("state", "pending")
    entry.setdefault("event", event_of(entry))
    from nucleo.circuit import ask_trace          # ONE live question per act: the one before is superseded
    ask_trace.superseded(uid, artefact(uid), entry)
    keep(uid, entry)
    if uid:
        try:
            from nucleo.circuit import ledger
            ledger.waiting(uid, ledger.USER_ANSWER, ask_id, str(entry.get("question") or ""), cls=entry["event"])
        except Exception as e:  # noqa: BLE001
            _note(e)
    _subscribe()
    opts = [str(o) for o in (entry.get("options") or []) if str(o or "").strip()]
    try:
        import bus
        bus.emit_sync("worker.ask", {"id": bus_id or uid, "task_id": uid or bus_id, "ask_id": ask_id,
                                     "corr_id": ask_id, "question": str(entry.get("question") or ""),
                                     "session": str(entry.get("session") or ""), "kind": kind_of(entry),
                                     **({"options": opts} if opts else {}),
                                     **({"reply": REPLY_TEXT} if entry.get("reply") == REPLY_TEXT else {})})
    except Exception as e:  # noqa: BLE001
        _note(e)
    return ask_id


def reshow(asks, born: float | None = None) -> int:
    """Put open questions back on screen (no voice): after a restart the screen that showed them is a new one. With
    `born` (the boot), one approved before it whose act never said it ran is asked again, saying so (`waits`, E1)."""
    from nucleo.circuit import waits
    _subscribe()
    n = 0
    for a in [*(asks or []), *(waits.cut_while_running(born) if born is not None else [])]:
        art = artefact(a["task_id"])
        if (a := waits.again_if_cut(a, art, born)).get("shown"):   # asked again: the asker put it on screen
            n += 1
            continue
        emit_ask(task_id=a["task_id"], ask_id=a["ask_id"], text=a.get("question") or art.get("question") or "",
                 session=str(art.get("session") or ""), options=art.get("options"), kind=kind_of(art),
                 reply=str(art.get("reply") or ""))
        n += 1
    return n


def again(p: dict) -> dict:
    """The waiting question of an open process (`board.open_processes`) said AGAIN by its gate, as it was asked and by its id — never re-worded (INI-083 H5c): the
    mouth notes it then, so his yes answers it; never twice in the turn that already said it (INI-042 H2)."""
    from nucleo.circuit import asked_last
    ask_id = str(p.get("ask_id") or "")
    return {"asked": str(p.get("question") or ""), "ask_id": ask_id,
            **({"already_asked": True} if asked_last.told_since_he_began(ask_id) else {"says": "door"}),
            "answers": list(artefact(str(p.get("key") or "")).get("options") or [])}
