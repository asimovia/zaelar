"""I8: what a run may do is judged per tool call from the run's batch — never from the model.

In F1 the gateway lets a read pass and refuses everything else. What stays for the reservation (F2's door, exercised
today only by its own tests) is the batch's AUTHORITY FLOOR: an effect rests on the person's entries, the first by
onset being its trigger, and a batch that carries anything else lends no authority at all. The `on` the model may
name is an attribution hint for telemetry and nothing more — unless the tool declares `on` as its own argument.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from conversation import envelopes as E
from conversation.types import Coverage, EnvelopeKind
ID_PREFIXES = {"x_": "legacy: an effect, its idempotency hash (bytes kept)"}  # its ids' kinds (runtime_ids)

CONTENT = frozenset({EnvelopeKind.USER_UTTERANCE, EnvelopeKind.USER_TEXT})


@dataclass(frozen=True)
class RunCtx:
    run_id: str
    request_id: str
    batch: dict[str, E.Envelope]                  # env id → envelope (the manager's, never the model's)
    endpoint: str | None = None                   # the device the run answers
    interventions: dict[str, int] = field(default_factory=dict)
    replay_trigger: str = ""          # identity of the held order, independent of this run’s verdict
    reviewed: frozenset[str] = frozenset()   # alerted interventions the model read whole in this run


#: The attribution hint a model may add to any call: telemetry, never authority. A tool that declares an argument of
#: that name owns it (recall's day): its argument reaches it, and nothing is read as the hint.
HINT = "on"


def _owns_hint(spec) -> bool:
    return HINT in (((getattr(spec, "schema", None) or {}).get("properties")) or {})


def hint(spec, args: dict):
    """The model's attribution hint on this call, or None where the tool owns the name."""
    return None if _owns_hint(spec) else (args or {}).get(HINT)


def own_args(spec, args: dict) -> dict:
    """The call's arguments as its tool takes them: the hint taken off, unless the tool declares it as its own."""
    return dict(args or {}) if _owns_hint(spec) else {k: v for k, v in (args or {}).items() if k != HINT}


def op_key(tool: str, args: dict) -> str:
    return f"{tool}:{json.dumps(args, sort_keys=True, separators=(',', ':'))}"


def effect_id(mandate: str, trigger: str, op: str) -> str:
    return "x_" + hashlib.sha256(f"{mandate}|{trigger}|{op}".encode()).hexdigest()[:20]


def whole(env: E.Envelope, ctx: RunCtx | None = None) -> bool:
    """An entry a run may seal — a text, or a voice heard whole (CRIT-CT1); the act and the publication read this."""
    if env.kind in CONTENT and not env.body.text.strip():
        return False
    return env.kind is EnvelopeKind.USER_TEXT or (env.kind is EnvelopeKind.USER_UTTERANCE
                                                  and (env.body.coverage is Coverage.FULL or
                                                       bool(ctx and env.refs.intervention_id in ctx.reviewed)))


def floor(ctx: RunCtx) -> list[E.Envelope] | None:
    """The person's entries an effect rests on, by onset — or None when the batch carries anyone else's."""
    content = [e for e in ctx.batch.values() if e.kind in CONTENT]
    if not content or any(not e.is_user for e in content):
        return None
    return sorted((e for e in content if e.body.text.strip()), key=lambda e: (e.onset_ms, e.accepted_ms, e.id))


def trigger(ctx: RunCtx) -> E.Envelope | None:
    """Keep the original whole trigger. An alerted-only order uses its first words and retains that key on replay."""
    users = floor(ctx) or []
    return next((e for e in users if e.id == ctx.replay_trigger), None) or next(
        (e for e in users if whole(e)), users[0] if users else None)
