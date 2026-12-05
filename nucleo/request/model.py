"""nucleo/request/model.py — every request that ACTS is a row of `tasks`, the inline ones included (V2-776 M1).

## Why

Audit of 2026-09-30: «what is going on» lived in six registries — the worker session (RAM), the just-ended
snapshot (RAM, five minutes), the task row (durable, quoted only as a fallback), the third-party errand, the list,
the scheduled job — and the INLINE turn, ~70 % of what the operator asks, left nothing durable at all: its spec in
RAM for thirty minutes, its harness goal for five, its outcome for forty-five seconds. A restart, or an hour of
silence, and the agent could not say what it had just done. Manual session 7850de3f is that: the list had finished
and the agent said «it's all still running».

So a request that acts — a widget data-op, a picture search — opens ONE row here, `kind="inline"`, with the
operator's own words as `goal`, and the row ends with the circuit's verdict. The executor does not change (the op
still runs detached, inline, in milliseconds); what changes is that the RECORD knows about it.

## The shape

  · `begin(text)` — the channel says which words this turn is about, once, before any lane runs. A ContextVar, so
    the detached op tasks the turn spawns inherit it (asyncio copies the context at `create_task`).
  · `opened(widget, action)` — the first op of the turn opens the row; the next ops of the SAME turn reuse it.
    One request, one row, however many calls it took.
  · the op's end is written by `circuit.settle` (the one writer of «done»): a spec that attested, a refusal, a spec the circuit settled
    unmet after its grace. A row that failed never reads better later in the same request.

What never opens a row: a turn with no words (the kickoff), a canvas gesture (show/close/minimize are not
requests of their own — they go through the canvas door, never through here), and a list STEP's own bookkeeping
(the list already writes its step rows; an op inside a step hangs from that step through `parent`).
"""
from __future__ import annotations

import contextvars
import itertools
import time

from loguru import logger

KIND = "inline"
#: The act a request row was opened by (`{"widget", "action"}`), kept beside the row — never in its `outcome`, which is
#: its result as said (INI-083 finding 4).
ACT = "act"

_TURN: contextvars.ContextVar = contextvars.ContextVar("zaelar_request_turn", default=None)
_SEQ = itertools.count(1)


def begin(text: str, *, parent: str = "", origin: str = "voz", trace: str = "", brief=None) -> None:
    """This turn is about these words. No row yet — only an op opens one. `brief()`: its verdicts, when it has any."""
    t = " ".join(str(text or "").split())
    if t and not trace:
        from voice import trace as _trace      # the turn's own trace: its row is joined to its flow (V2-851)
        trace = _trace.current()
    _TURN.set({"text": t[:600], "parent": str(parent or ""), "origin": origin or "voz",
               "trace": str(trace or ""), "brief": brief} if t else None)
    if t:                                      # his words are his from the moment the turn is born — a door that runs
        from nucleo import his_words           # INSIDE this turn (the map pinning places he named) reads them; the
        his_words.note(t)                      # close only noted them after every tool of the turn had run


def current() -> dict | None:
    return _TURN.get()


def verdicts():   # the verdicts of this request's turn, by the reader that turn handed over (None without one)
    return reader() if (reader := (_TURN.get() or {}).get("brief")) is not None else None


def heard() -> str:
    """His words this turn — what an errand the turn opens carries to its sheet, so the row door judges rows by HIS
    subject, never by a title the model wrote (find-concert-tickets ES). A `[SISTEMA]` tail is still cut defensively
    (a list step or a kickoff may carry one); the notes mailbox that glued them on went in V2-851 F5. Never raises."""
    turn = _TURN.get()
    if not turn:
        return ""
    return " ".join(str(turn.get("text") or "").split("[SISTEMA]")[0].split())


def opened(widget: str, action: str, *, text: str = "") -> str:
    """The row of this turn's request, opened by its first op. '' when the turn named no request."""
    turn = _TURN.get()
    if turn is None and text:
        begin(text)
        turn = _TURN.get()
    if not turn:
        return ""
    if turn.get("uid"):
        return turn["uid"]
    from nucleo.circuit import ledger as _tasks
    _ts = _tasks.store()
    from nucleo.runtime_ids import boot_id
    uid = f"{boot_id()}-i{next(_SEQ)}"
    now = int(time.time())
    title = turn["text"][:80]
    try:
        from widgets import runtime
        surface = str((runtime.get(str(widget).split("::", 1)[0]) or {}).get("surface") or "")
    except Exception as e:  # noqa: BLE001
        logger.debug(f"request_row: the card's surface unread ({e})")
        surface = ""
    try:
        _ts.task_put({"id": uid, "title": title, "goal": turn["text"], "kind": KIND, "mode": "now",
                      "state": "running", "visible": True, "origin": turn.get("origin") or "voz",
                      "surface": surface or str(widget).split("::", 1)[0],
                      "sheet": str(widget) if "::" in str(widget) else "", "trace_id": turn.get("trace") or "",
                      "parent_id": turn.get("parent") or "", "created_at": now, "started_at": now})
        kept_act(uid, widget, action)
    except Exception as e:  # noqa: BLE001 — a request that could not be recorded still runs
        logger.debug(f"request_row: could not open ({e})")
        return ""
    turn["uid"] = uid
    return uid



def kept_act(uid: str, widget: str, action: str) -> None:
    """The act this row is about, in its own slot (`ACT`)."""
    from nucleo.circuit import ledger as _tasks
    _tasks.store().artifact_put(uid, ACT, {"widget": str(widget), "action": str(action)})


def act_of(uid: str) -> tuple[str, str]:
    """(widget, action) the row was opened by, or ("", "")."""
    try:
        from nucleo.circuit import ledger as _tasks
        got = _tasks.store().artifact_get(str(uid or ""), ACT) or {}
        return str(got.get("widget") or ""), str(got.get("action") or "")
    except Exception as e:  # noqa: BLE001
        logger.debug(f"request_row: act unread ({e!r})")
        return "", ""
