"""The cover: the ONE line said while a voice answer works (2026-11-21, V2-943). The host chooses it as the run starts
(`Words.cover`, beside the model) and it is said by voice, once per REQUEST, only where there is work — before the
first tool of a step with no word of the answer before it. Its `says` row has `origin: cover`: it answers nothing."""
from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from conversation.manager import hold
from conversation.mouth import Device, choose
from conversation.ports import COVER, StaleEpoch

if TYPE_CHECKING:
    from conversation.manager.loop import Conversation, Running


def _emit(conv, label, r, **payload) -> None:
    from conversation.manager.ending import _emit as emit
    emit(conv, label, r, **payload)


def _his_text(r) -> str:
    from conversation.manager.say import _his_text as his
    return his(r)


def start(conv: "Conversation", r: "Running") -> None:
    """The host starts choosing the run's cover line now, in parallel with the model: Jev's choice is ready by the time a
    tool is called. Nothing without the host's `cover`. One per REQUEST, not per run: a run cut where it waited
    (`stop.cut`) comes back with his new words, and a request whose cover already sounded is not covered again."""
    if getattr(conv.words, "cover", None) is None or r.cover is not None:
        return
    if any(row.get("origin") == COVER and row.get("req") in r.requests
           for _k, row in conv.store.view(conv.account).recent("says", 8)):
        r.covered = True
        return
    r.cover = asyncio.ensure_future(asyncio.to_thread(conv.words.cover, _his_text(r), ""))


async def say(conv: "Conversation", r: "Running", hint: str, args: dict | None = None) -> None:
    """Say the cover line once per request, only where there IS work: before the first tool of a step with no word of
    the answer before it (`hint`: that tool). By voice only, on a device the reply would speak on, never over his open
    voice, never in a run being stopped. A turn with no tool has none — a late first token is not work (2026-11-21: «Vaya.»
    heard «Vale…» and then nothing). The host's choice waits at most `cover_pick_ms`: late, nothing is said."""
    if r.covered or r.interrupt is not None or r.cover is None or hint in conv.cfg.cover_never_before:
        return
    sounds = getattr(conv.tools, "sounds", None)
    if sounds is not None and sounds(hint, args or {}):
        r.covered = True                    # it starts what he hears: the sound is the answer, never a line before it
        return
    r.covered = True
    device = conv.devices.get(r.ctx.endpoint or "", Device(r.ctx.endpoint))
    if "voice" not in choose(tuple(r.ctx.batch.values()), device, text_gets_voice=False).channels:
        return
    if hold.open_on(conv, *hold.devices_of(r)) is not None:
        return
    line = await _line(conv, r, hint)
    if not line or r.interrupt is not None or hold.open_on(conv, *hold.devices_of(r)) is not None:
        return
    _emit(conv, "command", r, command=COVER, hint=hint, chars=len(line))
    try:
        await conv.speaker.say(run_id=r.run_id, request_id=r.ctx.request_id, text=line, channels=frozenset({"voice"}),
                               endpoint=r.ctx.endpoint, trace=r.trace, origin=COVER)
        r.cover_said = True
    except (StaleEpoch, asyncio.CancelledError):
        raise
    except Exception as e:  # noqa: BLE001 — a mouth that fails on a cover never fails the run
        _emit(conv, "command", r, command="mouth_failed", error=type(e).__name__)


async def _line(conv: "Conversation", r: "Running", hint: str) -> str:
    """The host's cover line for `hint`, waited at most `cover_pick_ms`: "" late, failed or with no host cover."""
    try:
        return str(await asyncio.wait_for(asyncio.to_thread(conv.words.cover, _his_text(r), hint),
                                          conv.cfg.cover_pick_ms / 1000) or "").strip()
    except Exception as e:  # noqa: BLE001 — late or failed: no cover this time, the answer is what matters
        _emit(conv, "command", r, command="cover_skipped", reason=type(e).__name__)
        return ""


#: the close of a run whose acts only handed his words on, and its silent reason (one of the host's own silences)
HANDED = "handed"


async def handed(conv: "Conversation", r: "Running", batch, steps: list) -> None:
    """Every act of this answer only handed his words on (its receipt `says: cover`): the model read nothing of what
    they did, so he hears the cover line alone — already said at the tool's seam, or now as the reply — never the
    model's words about it. Whoever took them tells him the rest."""
    from conversation.manager import act, say
    hint = next(c.name for c, _res in reversed(steps) if getattr(c, "call_id", "") not in act.PSEUDO)
    # an answer that only handed his words on always has its acknowledgement: a choice that came late is asked again,
    line = "" if r.cover_said else (await _line(conv, r, hint) or await _line(conv, r, hint))   # and the host's
    # second answer is its picker's (no model: `Words.cover` never waits twice for one question)
    _emit(conv, "command", r, command=HANDED, said=bool(line), covered=r.cover_said)
    if line:
        await say._publish(conv, r, batch, line, act._real(steps))
    else:
        say._silent(conv, r, HANDED, conv.clock.now_ms())
