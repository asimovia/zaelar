"""What every exit of a run uses: its stop, its telemetry line, its close and the batch's zone and requests.
Split out of `run.py`; it imports nothing of the run's other files."""
from __future__ import annotations

from typing import TYPE_CHECKING

from conversation.gateway import seal as SEAL
from conversation.inbox.mailbox import Batch
from conversation.inbox import ordering
from conversation.ports import COVER as PORT_COVER
from conversation.types import EnvelopeKind

if TYPE_CHECKING:
    from conversation.manager.loop import Conversation, Running


REQUEST_KINDS = (EnvelopeKind.USER_UTTERANCE, EnvelopeKind.USER_TEXT)


class _Stop(Exception):
    """End the run here with this outcome (raised at a checkpoint)."""


class _Stalled(_Stop):
    """The liveness closed the run's requests `stalled`: they still owe him a line (never silence)."""


def _emit(conv: "Conversation", label: str, r: "Running | None", **payload) -> None:
    refs = {"run": r.run_id, "req": r.requests[0] if r and r.requests else None,
            "endpoint": r.ctx.endpoint if r else None} if r else {}
    conv.em.emit("conv_run", label, owner="manager", cause={"kind": "batch"}, refs=refs, **payload)


def close(conv: "Conversation", req: str, to: str, label: str, run: "Running | None" = None, **metrics) -> bool:
    """Move a request to its end and say so — at most once: the move is a compare-and-set from `open`. Its
    intervention is final from then on: nothing seals it later. A request closed by a run carries that run, and its
    close joins that run's flow: every request of a batch, not only the first, is answered there."""
    with conv.book.tx() as b:
        row = b.get(req)
        if row is None or row["state"] != "open":
            return False
        b.move(req, to, reason=metrics.get("reason"), cause={"kind": "close", "ref": label})
        opened = row["data"].get("sealed_ms", row["created_ms"])
        iv = row["data"].get("iv")
        if iv:
            SEAL.finish(b.tx, iv, b.now)
    from conversation.manager import hold
    hold.closed(conv, row, to, metrics.get("reason"))   # an order that outlived its run ends with its last request
    answered_by = {"model": run.model[0], "provider": run.model[1]} if run and run.model[0] else {}
    order = next((str(a)[len(hold.ORDER):] for a in row.get("attached") or () if str(a).startswith(hold.ORDER)), "")
    conv.em.emit("conv_close", label, owner="manager", cause={"kind": "request", "ref": req},
                 refs={"req": req, "run": run.run_id if run else None}, trace=run.trace if run else None,
                 total_ms=conv.clock.now_ms() - opened, **answered_by, **({"order": order} if order else {}), **metrics)
    return True


def _grace(conv: "Conversation", batch: Batch, rest: bool = False) -> int | None:
    """Not before: a ready reply, `complete_grace_ms` from the close of the batch's last voice entry — whatever the
    model or the marks read of his thought; a silent close that waits for his rest (`rest`), `incomplete_grace_ms`.
    A batch with no voice entry has none."""
    closes = [e.sealed_ms for e in batch.envelopes if e.is_user and e.kind is EnvelopeKind.USER_UTTERANCE]
    return ordering.publish_at(closes, conv.cfg.incomplete_grace_ms if rest else conv.cfg.complete_grace_ms)


def _zone(conv: "Conversation", now: int) -> tuple[int, str]:
    """His local zone at `now` (the `Clock` port's optional `zone`): UTC when the clock does not say."""
    return getattr(conv.clock, "zone", lambda _t: (0, "UTC"))(now)


def _open(conv: "Conversation", r: "Running") -> list[str]:
    """The run's requests still open: none, once a run has ended — answered, silent, failed or handed back."""
    mine = set(r.requests)
    return [row["id"] for _k, row in conv.store.view(conv.account).scan("items", ("open",)) if row["id"] in mine]


def _requests(batch: Batch) -> tuple[str, ...]:
    return tuple(dict.fromkeys(f"r_{e.refs.intervention_id}" for e in batch.envelopes
                               if e.kind in REQUEST_KINDS and e.refs.intervention_id))


#: where a line we said came from (`says.origin`): the model's reply, a reply restated after a refused figure, the
#: honest line for a figure it could not confirm (and its second wording), the language's failure line — and a
#: notice, which answers nothing
REPLY, RESTATED, UNVERIFIED, FAILURE, DOOR = "reply", "restated", "unverified_fact", "failure", "door"
#: the host's line of what the run's receipts say, said in place of the model's words (`order._by_receipt`)
RECEIPT = "receipt"


UNVERIFIED_ALT = "unverified_fact_alt"


LISTENING = "listening"                 # half a thought whose rest never came: «go on, I'm listening»


COVER = PORT_COVER                      # the line said while a voice answer works: no answer, never one to repeat
