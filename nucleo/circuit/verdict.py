"""nucleo/circuit/verdict.py — ONE vocabulary for how a request ended (refactor2710-02 T-00).

Five tables named the same endings with their own values (a row closed `gave_up` ranked like `met`; memory decided
«delivered» by a value's position). Now each verdict is declared ONCE, with everything a reader needs from it:
  · `ending`    — does the request end on it (a non-ending is never settled, never ranked);
  · `delivered` — did the worker hand something over (memory keeps the result; only `met` was checked);
  · `rank`      — «a later op never improves a failed row»: a settle with a lower rank does not overwrite;
  · `row_state` — the row's LIFECYCLE state (finished or not); what it was worth is the verdict beside it;
  · the mouth's line is `reply_<name>` (the 03);
  · `instruction` — the outcome sentence a composed delivery is built on (to the model, never to him);
  · `label`     — the event every settle emits (`kind="verdict"`), with the turn's trace.

`retrying` is `started` with `tries ≥ 1` (a relaunch is a new start), `gave_up` is `unmet` with `tries_left = 0`, and
an unreadable attest is `unverifiable` at an ending — fields, not values.
"""
from __future__ import annotations

from dataclasses import dataclass

from loguru import logger


@dataclass(frozen=True)
class Verdict:
    name: str
    ending: bool
    delivered: bool
    rank: int | None
    row_state: str
    instruction: str
    label: str


#: The eight, declared once (named constants, one per value).
(STARTED, MET, UNDECLARED, UNVERIFIABLE, UNMET, CANNOT, ASKED, SKIPPED) = (
    Verdict("started", False, False, None, "running", "",
            "▶️ veredicto: en marcha — el acto se lanzó y su estado final aún no consta"),
    Verdict("met", True, True, 0, "done",
            "It is done, and you checked the result yourself.",
            "✅ veredicto: cumplido y comprobado"),
    # D3 (2026-11-25): only a worker's TASK with no `done_when` (its product is words: a report, a plan) ends here; an act
    # never does — every offered action declares its end state (`widgets/validator_actions._validate_end_states`).
    Verdict("undeclared", True, True, 1, "done", "It is done.",
            "🤷 veredicto: sin condición declarada — no se afirma nada"),
    Verdict("unverifiable", True, True, 2, "done",
            "The work was done, but you could NOT check the result yourself — say so plainly: done, "
            "unverified. Never say it is done as a fact.",
            "🫥 veredicto: hecho pero no verificable"),
    Verdict("unmet", True, False, 3, "failed",
            "It could not be completed. Say what is missing; do not dress it up.",
            "❌ veredicto: sin cumplir"),
    Verdict("cannot", True, False, 3, "failed", "It cannot be done. Say why, once, with no promise of later.",
            "🚫 veredicto: no se puede — no se lanzó nada"),
    Verdict("asked", False, False, None, "waiting", "",
            "❓ veredicto: el turno termina en una pregunta nuestra"),
    Verdict("skipped", False, False, None, "cancelled", "",
            "⏭ veredicto: no se juzga (cancelada o relevada)"),
)

#: WHY a row ended, as a CODE (INI-083 finding 4): the closed vocabulary of `circuit.settle(why=…)`, kept in the row's
#: ending (`circuit.ENDING`). Each code has ONE English line, for a model that reads the row; what HE hears is worded
#: by its own reader in his language. The row's `outcome` keeps only the fact the writer had (an error, his words, the
#: other row), never a sentence of the core. `no_ack` (V2-884 A6): asked, never said as done nor as failed.
REASONS = {
    "retry_refused": "the dispatch door refused the delayed retry",
    "retry_failed": "the delayed retry could not be dispatched",
    "no_ack": "asked; the widget has not confirmed it happened",
    "no_visible_change": "no visible change: the widget already was so",
    "no_send_echo": "no echo of the send arrived within its grace",
    "superseded": "relieved by a later order",
    "clock_not_written": "its clock could not be written",
    "no_act_held": "it held no act to run",
    "withdrawn": "withdrawn before it ran",
    "lived_out": "its lifetime ended",
    "missed": "its time passed while the agent was off, and it was to be dropped then",
    "delivered_in_turn": "delivered in the turn, no worker",
    "send_refused": "he said no to the send",
    "said_no": "he said no to the act that ends it",
    "stopped": "stopped by him",
    "stopped_after": "he stopped it after its receipt was written: what it did stands",
    "not_confirmed": "he did not confirm it",
    "not_told": "the remote agent's result could not be told",
    "answered": "he answered",
    "not_started": "the answered task could not be started",
    "clarify_closed": "the clarification closed",
    "ran_on_yes": "it ran on his yes",
    "failed_on_yes": "it failed on his yes",
    "already_left": "the same act already left on another row",
    "already_so": "nothing left to do: it already was so",
    "receipt_lost": "its receipt could not be followed",
    "worker_lost": "its worker could not be resumed to finish it",
    "send_confirmed": "the connector confirmed the send",
    "no_receipt": "no receipt from the connector",
    "already_in_task": "already being done in another task",
    "send_failed": "the connector said the send failed",
    "send_other": "it left, but its receipt names somebody else's chat",
    "lane_gone": "not sent: a message is a task now — ask for it again",
    "replaced": "replaced by a newer errand of his on the same conversation",
    "thread_lost": "it could not keep its conversation",
    "other_side_cancelled": "the other side cancelled the meeting",
    "declined": "he did not accept the proposed meeting",
    "verified": "done and verified",
    "no_end_state": "no end state could be read for this act",
    "paused_closed": "closed: it stayed paused past its wait",
    "no_answer": "closed: no answer to its question within its wait",
    "no_receiver": "closed: the process that would receive its answer is gone",
    "turn_ended": "closed when the turn ended; what it stopped came back",
    "never_sounded": "closed: its line never sounded",
    "out_of_energy": "cut: the account ran out of energy before it finished",
}

#: How an act is said by its receipt's verdict (CRIT-CT18) — ONE sentence, read by the turn's prefix and by the mouth out
#: of turn (`spoken_delivery.matter`), so a notice and an answer say an act the same way.
SAID = ("an act is said done only on done: met; started: begun, its end not seen — said so, never redone in this answer; "
        "unverifiable: its outcome could not be confirmed — said so, never as done; unmet: what is missing")

ALL: dict[str, Verdict] = {v.name: v for v in (STARTED, MET, UNDECLARED, UNVERIFIABLE, UNMET, CANNOT, ASKED, SKIPPED)}

#: What older rows and records still carry, read as the one vocabulary (a stored row outlives a release).
_STORED = {"retrying": STARTED, "gave_up": UNMET, "open": STARTED}


def of(name) -> Verdict | None:
    """The verdict a stored or written name means, or None for a name no verdict has (an empty field included)."""
    n = str(name or "").strip()
    return ALL.get(n) or _STORED.get(n)


def of_row(row: dict | None) -> Verdict | None:
    """The receipt a task ROW gives an act told out of turn: its ending's verdict once it ended, `started` while it lives,
    `unverifiable` with no verdict read back. None with no row: a notice of no task carries no receipt at all."""
    if not row:
        return None
    from nucleo.circuit import ledger      # the one importer of the task store
    if str(row.get("state") or "") in ledger.store().LIVE_STATES:
        return STARTED
    v = of(row.get("verdict"))
    return v if v is not None and v.ending else UNVERIFIABLE


def from_attest(out) -> Verdict:
    """`spec.attest`'s answer: True met · False unmet · None (unreadable) unverifiable."""
    return {True: MET, False: UNMET}.get(out, UNVERIFIABLE)


def keeps(prev, new) -> bool:
    """True when a row already settled `prev` must keep it over `new`: a later op never improves a failed row."""
    p, n = of(prev), of(new)
    return bool(p and n and p is not n and p.rank is not None and n.rank is not None and p.rank >= n.rank)


def emit(v: Verdict, *, text: str = "", trace: str = "", **extra) -> None:
    """The settle's event, with the trace of the turn it belongs to (the observer stamps the current one when the
    caller has none). Never raises."""
    try:
        from voice import observer
        fields = {"cat": "circuit", "verdict": v.name, "delivered": v.delivered, "row_state": v.row_state, **extra}
        if trace:
            fields["trace"] = trace
        observer.emit("verdict", v.label, text=str(text or "")[:200], role="system", extra=fields)
    except Exception as e:  # noqa: BLE001 — an event that cannot be emitted never decides an ending
        logger.debug(f"verdict: event not emitted — {type(e).__name__}: {e}")
