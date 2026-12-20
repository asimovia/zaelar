"""Keep ONE incoming batch: nothing decides his words before the model. A reply can accept only the suggestion it directly follows, taken once, so a later batch or another run of ours carries none."""
from __future__ import annotations

import logging

_last = dict(said="")     # a record of the batch in course, never a table


def said() -> str:
    """His words in the batch the manager is answering now (one batch at a time per account)."""
    return _last["said"]


def take_suggestion() -> str:
    return _last.pop("suggestion", "")


class HostRoute:
    """The port before the model: it KEEPS his words of the batch and takes none (S4 — one decider: the model)."""

    _suggestion = None

    def suggest(self, account: str, run: str) -> None:
        self._suggestion = (account, run)

    def remember(self, account: str, text: str) -> None:
        from nucleo.conversation_host import route
        ref, self._suggestion = self._suggestion, None
        _last.update(said=text, suggestion=route.suggestion(ref[1]) if ref and ref[0] == account else "")
        from nucleo.conversation_host import look_now
        look_now.heard_him()                  # a look-now question waits no more on its clock: the turn decides (INI-042 H5)

    async def take(self, account: str, text: str) -> str | None:
        import asyncio
        self.remember(account, text)
        return await asyncio.to_thread(answered, text)

    def heard_open(self, account: str) -> str:
        """`#n` of the task whose consent question he heard last and still waits ("" none): the same reading as
        `answered`, without deciding anything."""
        from nucleo.circuit import ledger
        p = _heard_last()
        return f"#{ledger.number_of(p['key']) or p['key']}" if p else ""

    async def shortcut(self, account: str, text: str):
        """Its first stage that can act (`shortcut.call`): his whole utterance as the declared act it is verbatim, when
        the manifest and the screen allow it now — the shipped rows and the ones this account learned; the manager runs
        it through its gateway; None, the model's."""
        import asyncio
        from nucleo.conversation_host import shortcut
        return await asyncio.to_thread(shortcut.call, text, account)


def answered(text: str) -> str | None:
    """His words ARE one of the two declared answers (`consent_ask.declared_answer`) of the OPEN consent question he
    was told last (`asked_last.last`): the host delivers them to that row through the one answer door
    (`switchboard.act.deliver`, as `task_say` would) before any model, and the line said is the acknowledgement
    `task_say` gets — on our own one-step question, the receipt of what it did (P4); on a worker's held act (any consent
    question, `asker.kind_of`), his no as nothing done, his yes as the act under way (`acted_running`: never «done»
    before the act's receipt, never a cover picked by likeness to his words), its receipt saying how it ends. None — no such question, other
    words, or the door did not take them — and the model answers as always (V2-950 P6)."""
    from nucleo.circuit import asker
    from nucleo.request import consent_ask
    from nucleo.switchboard import act
    if (p := _heard_last()) is not None:     # a consent question, ours or a worker's held act — never its own question
        entry = p.get("observed") or asker.artefact(str(p.get("key") or ""))
        verdict = consent_ask.declared_answer(text, entry.get("options") or None)
        inline = bool(entry.get("inline"))
        if verdict is None or not act.deliver(p, text, proven=verdict, wait=act.ANSWER_S, observed=entry):
            return None
        from conversation.manager.before_model import observation
        if state := observation.get():
            trace_answer(state, "literal", binding(state), p["ask_id"], verdict)
        if (entry.get("retained") or {}).get("resumes"):
            return ""                        # a look-now question (INI-042 H5): taken, nothing to say — what sounds is his
        current = asker.artefact(str(p["key"]))
        claim = current.get("claim") or {}
        if (current.get("gen") != entry.get("gen") or current.get("decision") != verdict
                or claim.get("state") not in ("started", "done")):
            return ""
        if verdict == "no" and claim["state"] != "done":
            return ""
        if verdict == "yes" and not (claim.get("receipts") or {}).get("started"):
            return ""
        from nucleo.conversation_host import acts_widget   # its own one-step act: what it did, as task_say says it
        if inline and not (got := acts_widget.ran(str(p["key"]), entry, verdict)).get("errand"):
            return acts_widget.ran_line(got, entry, text)      # …a yes that STARTED its errand: the fixed ack below
        if verdict == "no":                  # handed on as its pick (`proven`): the door takes it as his no — never covered
            wid, action, _payload = consent_ask.act_of(entry.get("retained") or {})
            return acts_widget.ran_line({"answered": "no", "done": "cancelled"},
                                        {"retained": {"widget": wid, "action": action}}, text)
        wid, action, _payload = consent_ask.act_of(entry.get("retained") or {})   # his yes to ANY held act: under way,
        return acts_widget.ran_line({"done": "started"}, {"retained": {"widget": wid, "action": action}}, text, rest="")
        # never «done» before the act's receipt (INI-083 N3), never a cover chosen by its likeness to his «yes» (H2)
    return None


def _heard_last() -> dict | None:
    """The open process whose CONSENT question (ours, or a worker's held act) he was told last, his words begun after
    it (`asked_last.last`); None when there is none."""
    from nucleo.circuit import asked_last, asker
    from nucleo.switchboard import board
    from conversation.manager.before_model import observation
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


def handed(uid, accepted):
    """One link per destination selected by the conversation, independent of the worker's later acknowledgement."""
    try:
        from conversation.manager.before_model import observation
        from voice import observer
        if state := observation.get():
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


def observe(state, bound, reading, judge):

    def receipt(status, rows, cut):
        def report(task=None):
            verdict, ms = "n/a", None
            if task:
                verdict, ms = ("unknown", None) if task.cancelled() or task.exception() else task.result()
            for actual, outcome in rows or [(None, status)]:
                trace_answer(state, "task_say", bound, actual, outcome, reading=reading, judge=verdict,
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
