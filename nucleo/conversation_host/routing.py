"""Keep ONE incoming batch: nothing decides his words before the model. A reply can accept only the suggestion it directly follows, taken once, so a later batch or another run of ours carries none."""
from __future__ import annotations

import asyncio
import logging
from conversation.manager.before_model import observation, receipts
from conversation.ports import ToolResult

_last = dict(said="")     # a record of the batch in course, never a table


def said() -> str:
    """His words in the batch the manager is answering now (one batch at a time per account)."""
    return _last["said"]


def entered() -> dict | None:
    """The inbox seal and interventions of that batch: the order its words entered in (`Mailbox.unaccounted`)."""
    return _last.get("entered")


def take_suggestion() -> str:
    return _last.pop("suggestion", "")


class HostRoute:
    """The port before the model: it KEEPS his words of the batch and takes none (S4 — one decider: the model)."""

    _suggestion = None

    def suggest(self, account: str, run: str) -> None:
        self._suggestion = (account, run)

    def remember(self, account: str, text: str) -> None:
        from nucleo.circuit import asked_last
        from nucleo.conversation_host import look_now, route
        asked_last.entered(observation.get())
        ref, self._suggestion = self._suggestion, None
        _last.update(said=text, suggestion=route.suggestion(ref[1]) if ref and ref[0] == account else "",
                     entered=(observation.get() or {}).get("entered"))
        look_now.heard_him()                  # a look-now question waits no more on its clock: the turn decides (INI-042 H5)

    async def take(self, account: str, text: str) -> str | None:
        self.remember(account, text)
        return await asyncio.to_thread(answered, text)

    def heard_open(self, account: str) -> str:
        """Return the task number of the last presented consent question still waiting."""
        from nucleo.circuit import ledger
        p = _heard_last()
        return f"#{ledger.number_of(p['key']) or p['key']}" if p else ""

    async def shortcut(self, account: str, text: str):
        """Try an exact declared action allowed by the manifest and screen. Otherwise defer to the model."""
        from nucleo.conversation_host import shortcut
        return await asyncio.to_thread(shortcut.call, text, account)


def answered(text: str) -> str | None:
    """Bind only to the presented question. Distinguish consumption from confirmed execution."""
    from nucleo.circuit import asker
    from nucleo.request import consent_ask
    from nucleo.switchboard import act
    if (p := _heard_last()) is not None:     # a consent question, ours or a worker's held act — never its own question
        entry = p.get("observed") or asker.artefact(str(p.get("key") or ""))
        verdict = consent_ask.declared_answer(text, entry.get("options") or None)
        inline = bool(entry.get("inline"))
        from nucleo.conversation_host import acts_widget
        if verdict is None:
            return None
        if not act.deliver(p, text, proven=verdict, wait=act.ANSWER_S, observed=entry):
            return acts_widget.ran_line({"outcome": "unknown"}, entry, text) if uncertain(p, entry) else None
        if state := observation.get():
            trace_answer(state, "literal", binding(state), p["ask_id"], verdict)
        if (entry.get("retained") or {}).get("resumes"):
            return ""                        # a look-now question (INI-042 H5): taken, nothing to say — what sounds is his
        if verdict == "no":                  # his no, taken by the answer door: nothing runs — told at once, never
            now = asker.artefact(str(p["key"]))          # over another generation or a recorded yes
            if now.get("gen") != entry.get("gen") or now.get("decision") not in (None, "", "no"):
                return ""
            wid, action, _payload = consent_ask.act_of(entry.get("retained") or {})
            return acts_widget.ran_line({"answered": "no", "done": "cancelled"},
                                        {"retained": {"widget": wid, "action": action}}, text)
        current = asker.artefact(str(p["key"]))
        claim = current.get("claim") or {}
        if (current.get("gen") != entry.get("gen") or current.get("decision") != verdict
                or claim.get("state") not in ("started", "done")):
            return ""
        if verdict == "yes" and not (claim.get("receipts") or {}).get("started"):
            return ""
        if inline and not (got := acts_widget.ran(str(p["key"]), entry, verdict)).get("errand"):
            return acts_widget.ran_line(got, entry, text)      # …a yes that STARTED its errand: the fixed ack below
        wid, action, _payload = consent_ask.act_of(entry.get("retained") or {})   # his yes to ANY held act: under way,
        return acts_widget.ran_line({"done": "started"}, {"retained": {"widget": wid, "action": action}}, text, rest="")
        # never «done» before the act's receipt (INI-083 N3), never a cover chosen by its likeness to his «yes» (H2)
    return None


def uncertain(p, observed):
    from nucleo.circuit import asker
    current = asker.artefact(p["key"])
    return bool(observed.get("gen") and current.get("gen") == observed["gen"] and current.get("ask_id") == p["ask_id"]
                and (current.get("claim") or {}).get("state") == "unknown")


def _heard_last() -> dict | None:
    """Return only the consent question presented before this reply began."""
    from nucleo.circuit import asked_last, asker
    from nucleo.switchboard import board
    run = observation.get() or {}
    target = binding(run) if "origin" in run else None
    if "origin" in run and not target:
        return None
    for p in (board.open_processes(ask_id=target) if target else board.open_processes()):
        entry = asker.artefact(str(p.get("key") or "")) if p.get("ask_id") else {}
        if (p.get("state") == board.WAITING and asker.kind_of(entry) == asker.KIND_CONSENT
                and entry.get("ask_id") == p["ask_id"] and asked_last.last(p["ask_id"], gen=entry.get("gen"))):
            return {**p, "observed": entry}
    return None


def stopped(targets, row, sessions):
    """Keep the original row identities while cancellation runs on the registry loop."""
    state = observation.get()
    if targets and state is not None:
        state.setdefault("stopped_rows", set()).update(
            {row["id"]} if row else {sessions.get(key) or key for key in targets})


def handed(uid, accepted):
    """One link per destination selected by the conversation, independent of the worker's later acknowledgement."""
    state = observation.get()
    if accepted and state is not None:
        state.setdefault("recorded_rows", set()).add(uid)
    try:
        from voice import observer
        if state:
            observer.emit("task", "task input route", role="system", extra={
                "run": state["run"], "task_id": uid, "intervention_id": state["iv"],
                "stage": "handoff", "result": "submitted" if accepted else "refused"})
    except Exception as exc:  # noqa: BLE001 — telemetry never changes a delivery
        logging.getLogger(__name__).debug("route observation unavailable: %s", type(exc).__name__)


def binding(state):
    try:
        from nucleo.circuit import asked_last
        if "origin" in state:
            return (asked_last.bound(origin=state["origin"], typed=state.get("typed")) or {}).get("ask_id")
        return (asked_last.bound(state["iv"]) or {}).get("ask_id")
    except Exception as exc:  # noqa: BLE001 — shadow cannot change a literal delivery
        logging.getLogger(__name__).debug("binding unavailable: %s", type(exc).__name__)
        return None


def unresolved(which, p, verdict):
    if (log := receipts.get()) is not None:
        log.append((p["ask_id"], verdict))
    if verdict == "taken":                    # his answer to this question is already taken and carried: nothing asked
        return ToolResult("ok", {"task": which, "answer_taken": True})
    if verdict == "separate":
        return ToolResult("refused", {"reason": "independent_request", "delivered": False,
                                      "note": "Handle independently. For a new task use start_task without amends."})
    from nucleo.circuit import asked_last     # his answer is what could not be read — never WHICH: its door's own
    door = asked_last.again(p) if str(p.get("question") or "").strip() else {}     # question again, same id and gen
    return ToolResult("failed", {"task": which, "delivered": False, "reason": "uncertain_answer", "asks": "answer",
                                 **door})


def observe(state, bound, reading, judge, route="task_say", sure=False):
    def receipt(status, rows, cut):
        def report(task=None):
            verdict, ms = "n/a", None
            if task:
                verdict, ms = ("unknown", None) if task.cancelled() or task.exception() else task.result()
            for actual, outcome in rows or [(None, status)]:
                trace_answer(state, route, bound, actual, outcome, reading=reading, judge=verdict,
                             certainty="sure" if sure else "unsure",
                             judge_ms=ms, cut=cut, presented="artefact", status=status)
        if judge:
            judge.add_done_callback(report)
        else:
            report()
    return receipt


def trace_answer(state, route, bound, actual, outcome, **fields):
    """Only identities and closed vocabularies. Never include the question, his words or the action payload."""
    try:
        from voice import observer
        observer.emit("task", "answer_shadow", role="system", extra={"run": state["run"], "iv": state["iv"],
                      "route": route, "bound": bound, "actual": actual, "outcome": outcome,
                      "reading": "n/a", "judge": "n/a", **fields})
    except Exception as exc:  # noqa: BLE001 — telemetry cannot change a delivery
        logging.getLogger(__name__).debug("answer trace unavailable: %s", type(exc).__name__)
