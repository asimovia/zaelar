"""The gateway: the ONLY door from a run to the world (I8).

Three branches, by the class the host derived from the tool's declared act (`ToolSpec.effect_class`; the package keeps
no list of tools): a READ passes; a local act (WRITE) is RESERVED — `reserve` seals every intervention of the person's
in the batch and reserves ONE row per logical operation in the same transaction (I1); an effect id is a hash of
(mandate, trigger, operation), so the same operation again is the same row and a new one is never minted;
`dispatch.submit` writes it ahead before the call, an unknown outcome is reconciled by looking, never resent; a call or
a receipt without a reservation cuts every write of the account (`disable_writes`). An act that LEAVES is refused
(`held`): its owner's door is not this one yet (F2 step 4). While the person speaks, every act is refused.

Contract for the adapters (F2): the `Tools` adapter performs a real external send ONLY through the engine's one exit
door, `connectors/exit.py` (its kill switch and its inventory included). This package never sends anything.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from conversation.config import Config
from conversation.gateway import authority as A
from conversation.gateway import seal as S
from conversation.ledger import Book
from conversation.ports import ACT_CLASS, Clock, ToolCall, ToolSpec
from conversation.telemetry import Emitter
from conversation.types import EffectClass, Ids, ItemKind

FLAGS = "flags"
OPS = "effect_ops"          # (trigger, operation) → its effect: a repeat is one read


def _shown(args: dict) -> dict:
    """An act's arguments as its event carries them: each bounded, as a read's are."""
    return {k: str(v)[:200] for k, v in (args or {}).items()}   # already its own (`A.own_args`)


@dataclass(frozen=True)
class Read:
    pass


@dataclass(frozen=True)
class Claimed:
    effect_id: str
    repeat: bool = False


@dataclass(frozen=True)
class Refused:
    reason: str      # unknown_tool · undeclared · held · person_speaking · asked_which · asked_answer · unsealed · no_authority · write_disabled …


#: Explain a refusal to prevent retries up to the step cap.
WHY = {"unsealed": "possible cut: no complete input established. Nothing ran. Do not repeat this act. "
                   "Ask for the missing part in your reply",
       "asked_which": "an act this answer made was refused asking him WHICH: nothing more is done until he answers — "
                      "read if you need to, then ask him; never pick another one yourself"}

#: Voice holds expire on silence. Questions and declined confirmations hold until the next run.
PERSON_SPEAKING, ASKED_WHICH, ASKED_ANSWER, DECLINED = "person_speaking", "asked_which", "asked_answer", "declined"
WHY[DECLINED] = "he declined the confirmation; no substitute act runs until his next order"
#: a hold by his voice said for what it is: the bare reason was called again twice and then told him «the agenda refused»
WHY[PERSON_SPEAKING] = ("HELD, not refused by the widget: he said something more while you were acting, and you have "
                        "not read it yet. Do not call this act again in this answer. Reply only what you did do, and "
                        "that this one waits for what he just said — never that it failed or that a widget refused it")
WHY[ASKED_ANSWER] = ("his answer to the open question could not be read: nothing changed — the authorization is "
                     "neither granted nor refused, and the same question stays open. Say only that question again; "
                     "never ask who, what or which unless a read in this answer brought new evidence; never pick or act")
#: the "did he ask?" reader found no order for this change: said for what it is, never «the widget refused it» (INI-103-T4)
WHY["unclear"] = WHY["not_requested"] = "he did not ask for this change: nothing changed. Ask him whether he wants it"
#: a refusal that asks declares WHAT is missing under `asks`, a closed vocabulary — each value its own hold:
#: `which` (what he named is not there, or is several) · `answer` (his answer to an open question could not be read)
ASKS = "asks"
HOLDS = {"which": ASKED_WHICH, "answer": ASKED_ANSWER}


def asked(data) -> str | None:
    """The hold an act's result (refused, or several to pick) declares by its `asks`, or None outside the vocabulary."""
    value = data.get(ASKS) if isinstance(data, dict) else None
    return HOLDS.get(value) if isinstance(value, str) else None


Decision = Read | Claimed | Refused


class _Abort(Exception):
    """Undo the whole transaction (a spent mandate included) and answer with this decision."""

    def __init__(self, decision: Decision) -> None:
        super().__init__(decision)
        self.decision = decision


class Gateway:
    def __init__(self, book: Book, account: str, config: Config, emitter: Emitter, clock: Clock, ids: Ids,
                 specs: Callable[[], dict[str, ToolSpec]], act_class: Callable[[str, dict], str] | None = None) -> None:
        self.book, self.account, self.cfg, self.em, self.clock, self.ids = book, account, config, emitter, clock, ids
        self.specs, self.act_class = specs, act_class
        self._said: list = []

    # ── telemetry, said after the transaction commits ───────────────────────────────────────────────────────────

    def _note(self, label: str, ctx: A.RunCtx | None, **payload) -> None:
        refs = {"run": ctx.run_id, "req": ctx.request_id, "endpoint": ctx.endpoint} if ctx else {}
        refs.update({k: payload.pop(k) for k in ("effect", "iv", "item", "req", "run") if k in payload})
        self._said.append((label, refs, payload))

    def _flush(self) -> None:
        said, self._said = self._said, []
        for label, refs, payload in said:
            # outside a run (a reservation's door, the writes switch) the effect is its own flow; the switch, «writes»
            trace = None if refs.get("run") or refs.get("req") else (refs.get("effect") or "writes")
            self.em.emit("conv_effect", label, owner="gateway", cause={"kind": "effect"}, refs=refs, trace=trace,
                         **payload)

    def _decide(self, fn) -> Decision:
        self._said = []
        try:
            with self.book.tx() as b:
                out = fn(b)
        except _Abort as stop:
            self._said = [s for s in self._said if s[0] == "refused"]
            self._flush()
            return stop.decision
        except BaseException:
            self._said = [s for s in self._said if s[0] in ("refused", "write_disabled")]
            self._flush()
            raise
        self._flush()
        return out

    # ── one tool call ───────────────────────────────────────────────────────────────────────────────────────────

    def request(self, ctx: A.RunCtx, call: ToolCall, *, held: str | None = None) -> Decision:
        """One tool call of a run: a read passes; a local act is reserved (`Claimed`, or the reservation's refusal);
        an act that leaves is refused (`held`) — and every act while the run's acts are held, with the hold's reason
        (`PERSON_SPEAKING`, a `HOLDS` value, `DECLINED`). The model's `on` is telemetry, never authority."""
        spec = self.specs().get(call.name)
        hint = A.hint(spec, call.args)
        if spec is None:
            reason = "unknown_tool"
        elif spec.effect_class is None:
            reason = "undeclared"
        elif spec.effect_class is EffectClass.READ:
            self._note("read", ctx, tool=call.name, effect_class=str(spec.effect_class), model_on=hint,
                       args={k: str(v)[:200] for k, v in A.own_args(spec, call.args).items()})   # what was read, bounded
            self._flush()
            return Read()
        elif held:
            reason = held
        elif spec.effect_class is EffectClass.WRITE:
            return self.reserve(ctx, call)
        else:
            reason = "held"
        self._note("refused", ctx, tool=call.name, reason=reason, act=getattr(spec, "act", None),
                   effect_class=str(spec.effect_class) if spec else None, model_on=hint)
        self._flush()
        return Refused(reason)

    def reserve(self, ctx: A.RunCtx, call: ToolCall) -> Decision:
        """Reserve the effect of one tool call on the batch's authority floor — the seals and the row in ONE
        transaction."""
        spec = self.specs().get(call.name)
        if spec is None or spec.effect_class is EffectClass.READ:
            self._note("refused", ctx, tool=call.name, reason="not_an_effect")
            self._flush()
            return Refused("not_an_effect")
        args = A.own_args(spec, call.args)
        # Resolve outside the transaction, before the manifest or alias can change during recovery.
        kind = self.act_class(call.name, args) if self.act_class else ""
        return self._decide(lambda b: self._effect(b, ctx, call.name, args, kind))

    def _refuse(self, ctx, tool: str, reason: str, **kw) -> Refused:
        self._note("refused", ctx, tool=tool, reason=reason, **kw)
        return Refused(reason)

    def _effect(self, b, ctx: A.RunCtx, tool: str, args: dict, act_class: str) -> Decision:
        if (b.tx.get(FLAGS, "write_disabled") or {}).get("on"):
            return self._refuse(ctx, tool, "write_disabled")
        users = A.floor(ctx)
        if not users:
            return self._refuse(ctx, tool, "no_authority")
        if not A.whole(users[-1], ctx):
            return self._refuse(ctx, tool, "unsealed", iv=users[-1].refs.intervention_id)
        users = [e for e in users if A.whole(e, ctx)]
        op = A.op_key(tool, args)
        trigger = A.trigger(ctx)
        existing = self._existing(b, trigger.id, op)
        if existing is not None and existing["state"] in ("rejected", "withdrawn"):
            return self._refuse(ctx, tool, f"repeat_of_{existing['state']}", effect=existing["id"])
        if existing is not None:              # the same operation on the same trigger: the SAME row
            self._note("claimed", ctx, tool=tool, effect=existing["id"], repeat=True, args=_shown(args))
            return Claimed(existing["id"], repeat=True)
        ivs = [e.refs.intervention_id for e in users]
        return self._reserve(b, ctx, trigger.id, trigger.id, op, tool, args, ivs, act_class)

    @staticmethod
    def _existing(b, trigger: str | None, op: str) -> dict | None:
        """The effect of this operation on this trigger, by its index (one read, never a scan of every effect)."""
        if trigger is None:
            return None
        ref = b.tx.get(OPS, f"{trigger}|{op}")
        return b.get(ref["effect"]) if ref else None

    def _reserve(self, b, ctx, mandate: str, trigger: str, op: str, tool: str, args: dict, ivs: list, act_class: str) -> Decision:
        for iv in ivs:
            if not S.seal(b.tx, iv, b.now, reviewed=iv in ctx.reviewed):
                raise _Abort(self._refuse(ctx, tool, "unsealed", iv=iv))
            self._note("sealed", ctx, iv=iv)
        eid = A.effect_id(mandate, trigger, op)
        from conversation.composer.blocks import act_summary
        row, new = b.open_unique(ItemKind.EFFECT, eid, f"{mandate}|{trigger}|{op}", data={
            "tool": tool, "args": args, ACT_CLASS: act_class, "op": op, "mandate": mandate, "trigger": trigger, "run": ctx.run_id,
            "req": ctx.request_id, "endpoint": ctx.endpoint, "ivs": ivs,
            "summary": act_summary(tool, args)})      # written when it is reserved: OPEN names the act
        b.tx.put(OPS, f"{trigger}|{op}", {"effect": row["id"]})
        mine = (b.tx.get(OPS, trigger) or {}).get("effects") or []      # …and by its trigger alone, in the same write:
        b.tx.put(OPS, trigger, {"effects": list(dict.fromkeys(mine + [row["id"]]))})   # what it did, read back (`done_for`)
        self._note("claimed", ctx, tool=tool, effect=row["id"], mandate=mandate, repeat=not new, args=_shown(args))
        return Claimed(row["id"], repeat=not new)

    def standing(self, effect_id: str) -> dict:
        """Where a reserved effect stands now — its state, and what its effect was read back as (`done`, `why`) when
        it settled: a repeat of its operation is told this, never sent again."""
        def fn(b):
            row = b.get(effect_id) or {}
            data = row.get("data") or {}
            return {"state": row.get("state"), **{k: data[k] for k in ("done", "why") if isinstance(data.get(k), str)}}
        return self._decide(fn)

    def done_for(self, trigger: str | None) -> list[dict]:
        """The effects reserved on this trigger, in order, each with where it stands: what an order that went back to the
        inbox already did, read from the book — never from a run's memory, so a restart reads the same."""
        def fn(b):
            ids = (b.tx.get(OPS, trigger) or {}).get("effects") or [] if trigger else []
            rows = [b.get(i) for i in ids]
            return [{"id": r["id"], "state": r["state"], "tool": r["data"].get("tool"), "args": r["data"].get("args"),
                     **{k: r["data"][k] for k in ("done", "why", "said") if isinstance(r["data"].get(k), str)}}
                    for r in rows if r]
        return self._decide(fn)

    def disable_writes(self, reason: str) -> None:
        """Cut every write of the account (a leaving call reached dispatch without a valid reservation,
        or a receipt arrived for one). Reads go on."""
        def fn(b):
            b.tx.put(FLAGS, "write_disabled", {"on": True, "reason": reason, "t_ms": b.now})
            self._note("write_disabled", None, reason=reason)
        self._decide(fn)

    def seal_publication(self, ctx: A.RunCtx, ivs: list[str]) -> bool:
        """The first publication seals every intervention of the person's in the batch — all, or none and the run is
        fenced. ONE transaction."""
        def fn(b):
            for iv in ivs:
                if not S.seal(b.tx, iv, b.now, reviewed=iv in ctx.reviewed):
                    raise _Abort(self._refuse(ctx, "", "unsealed", iv=iv))
                self._note("sealed", ctx, iv=iv, by="publication")
            return Read()
        return isinstance(self._decide(fn), Read)
