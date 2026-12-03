"""R3 (plan v3.2 §4): our voice never starts while his voice is open — ONE predicate before any line by voice.

Before a line starts by voice on a device — a reply, a fixed line, a line owed, the rest of a cut line — the ear is
asked whether an intervention of his is open there (`open_on`): one with no word yet counts; a noise is discarded by
the ear on its own within `close_cap_ms` and stops holding then. There is no time bound: the resume window and the
hold's bound no longer let a line out over his voice.

A reply that is READY while his voice is open is parked (`park`), never dropped and never made again; its requests
are not swept as stalled while it waits. What he says meanwhile is another batch, run with that reply in view
(`note`): a reply to it replaces the waiting one (`absorb`: its requests and its batch go out with the new answer); a
`no_reply` marks that chunk not his — it never enters a run again — and the waiting reply still stands. That batch is
the MODEL's (`answered_by_model`): a shortcut's silent act cannot judge what the waiting reply still owes him. The
line of a run that ACTED, which is not restarted for his new words, waits the same way when words of his it has not
read are queued (`floor_his`): it never answers less than he has said.

Two ways out, neither over his voice: (a) everything closed on that device since his last words was not his — a
guard's discard, the ear's `no_words`, a chunk the model closed with no reply; never the tail of a voice that closed
(`no_voice`) — and `not_his_ms` passed since those words with no chunk of his waiting: it is said; (b) `monologue_max_ms` passed: it goes to the wall as text, never by voice.

A voice the host judged another person's (`foreign_voice`: the enrolled voice's verdicts on that device) holds
nothing: it is not his voice open. The host answers only where it has verdicts; with none, the voice holds.
"""
from __future__ import annotations

#: what the model of a later batch is told about the reply that waits (the prompt's own words)
NOTE = ("[a reply of yours waits to be said, ready for his {said} before these entries: «{text}» — a reply answers "
        "all of it and replaces it; no_reply if they add nothing, with not_his: true if they are not his]")


def open_on(conv, *endpoints: str | None) -> str | None:
    """An intervention of his open where a line would sound or where he spoke for it: on any of `endpoints`, or
    anywhere when one of them is no device with a live voice (the line goes to the voice that is live). Its id, or
    None."""
    anywhere = not endpoints or any(e is None or not getattr(conv.devices.get(e), "voice_live", False)
                                    for e in endpoints)
    foreign = conv.foreign_voice
    return next((iv for iv, onset, ep in conv.ear.open_interventions()
                 if (anywhere or ep in endpoints) and not (foreign is not None and foreign(ep, onset))), None)


def floor_his(conv, r, *, voice: bool = True) -> bool:
    """Is the floor his, for a line of this run? A line by voice: his voice is open where it would sound. Any line of a
    run that ACTED (it was not restarted for his new words, so it must not answer past them): his voice is open, or
    words of his it has not read are waiting to run — said now, it would answer less than he has said."""
    if (voice or r.claimed) and open_on(conv, *devices_of(r)) is not None:
        return True
    return r.claimed and conv.inbox.pending()


def speaking(conv, *endpoints: str | None) -> bool:
    """A voice of his that has brought a WORD is open on one of those devices: he is speaking there (a rise with no
    word yet — the tail of the piece that just closed, a noise — is not that)."""
    return any(iv in conv._heard and ep in endpoints for iv, _onset, ep in conv.ear.open_interventions())


def answered_by_model(conv) -> bool:
    """A reply waits for his voice: what he says next is answered by the model alone, which reads both — whether the
    new words replace it, add to it or leave it standing is a judgement, never a shortcut's silent act."""
    return conv.waiting is not None


def devices_of(r) -> tuple:
    """Where a run's line would sound, and every device his entries in it came from."""
    return tuple(dict.fromkeys([r.ctx.endpoint] + [e.endpoint for e in r.ctx.batch.values() if e.is_user]))


def park(conv, r, batch, text: str, steps: int) -> None:
    """A ready reply waits for his voice to close, as the run in wait (`conv.waiting`). One waits at a time: a newer
    answer takes the older one's requests and batch with it."""
    from conversation.manager.ending import _emit
    from conversation.types import MgrState
    absorb(conv, r)
    r.parked, r.waits_voice = (text, steps, batch, "voice"), True
    r.voice_parked_at = r.voice_parked_at or conv.clock.now_ms()
    conv.waiting = r
    if conv.current is r:
        conv.current = None
        if conv.state is MgrState.RUNNING:
            conv.state = MgrState.IDLE
    _emit(conv, "held", r, waits_for="voice_open")


def absorb(conv, r) -> None:
    """The run that answers now takes the waiting one's requests and batch: they are answered with it."""
    w = conv.waiting
    if w is None or w is r:
        return
    from conversation.manager.ending import _emit
    _emit(conv, "command", r, command="absorbed", run_absorbed=w.run_id, batch_envs=list(w.batch_ids))
    r.before = w.before + _his(w)
    r.requests = tuple(dict.fromkeys(w.requests + r.requests))
    r.batch_ids = tuple(dict.fromkeys(w.batch_ids + r.batch_ids))
    r.voice_parked_at = w.voice_parked_at
    r.not_his, r.quiet_from = w.not_his, w.quiet_from
    conv.waiting = None


def not_his(conv, endpoint: str | None) -> None:
    """Something closed on the waiting reply's device and it was not his: a guard's or the ear's discard, or a chunk
    the model judged not his (`no_reply` with `not_his`) — never one it found «adds nothing», which is his."""
    w = conv.waiting
    if w is not None and (endpoint is None or w.ctx.endpoint in (None, endpoint)):
        w.not_his += 1


def drop(conv, why: str, w=None) -> None:
    """A stop (of our voice, of the run, of everything; the button's cancel) — or a line that waited whose facts he
    changed since, or that has no true words now (`say._reread`, the run `w` about to publish it): the reply that waits
    is never said — its requests close `stopped`, its batch is accounted silent."""
    w = conv.waiting if w is None else w
    if w is None:
        return
    from conversation.manager.ending import _emit, close
    if conv.waiting is w:
        conv.waiting = None
    w.parked = None
    now = conv.clock.now_ms()
    conv.inbox.account(list(w.batch_ids), "silent", now, reason="stopped")
    for req in w.requests:
        close(conv, req, "silent", "stopped", w, reason=why)
    _emit(conv, "ended", w, outcome="stopped", reason=why, waited=True)


def his(conv) -> None:
    """Something of his was accepted while a reply waits: «everything since was not his» starts again from zero."""
    if conv.waiting is not None:
        conv.waiting.not_his = 0
        conv.waiting.quiet_from = conv.clock.now_ms()


def due(conv, now: int) -> str | None:
    """Why the waiting reply goes out now — `voice` (his voice closed), `not_his`, `wall` — or None while it waits."""
    w = conv.waiting
    if w is None or conv.current is not None or conv._run_task is not None:
        return None     # …a batch already taken from the inbox whose run has not set itself as current yet: it is no
                        # longer «pending» there, and this reply said now would go out ahead of the words it carries
    if not _open_requests(conv, w):             # the sweep closed them (he is owed the line): nothing to say
        conv.waiting = None
        return None
    if now - w.voice_parked_at >= conv.cfg.monologue_max_ms:
        return "wall"
    if w.publish_at is not None and now < w.publish_at:
        return None                             # its grace first, as any reply
    if conv.inbox.pending():
        return None                             # a chunk of his still to run: it runs first, with this reply in view
    if open_on(conv, *devices_of(w)) is None:
        return "voice"
    if now - max(w.voice_parked_at, w.quiet_from) >= conv.cfg.not_his_ms and w.not_his > 0:
        return "not_his"                        # that long since his last words, and nothing since was his
    return None


def note(conv, r) -> str:
    """The line the model of a later batch reads about the reply that waits, or ""."""
    w = conv.waiting
    if w is None or w is r or not w.parked:
        return ""
    said = " ".join(f"«{t}»" for t in w.before + _his(w))
    return NOTE.format(said=said or "words", text=w.parked[0])


def _open_requests(conv, r) -> bool:
    mine = set(r.requests)
    return any(row["id"] in mine for _k, row in conv.store.view(conv.account).scan("items", ("open",)))


def _his(r) -> tuple:
    return tuple(t for t in (str(getattr(e.body, "text", "") or "").strip() for e in r.ctx.batch.values()
                             if e.is_user) if t)


async def publish_waiting(conv) -> None:
    """A reply that waited for his voice goes out when it is due (`hold.due`): his voice closed, everything since was
    not his, or the monologue's ceiling (to the wall)."""
    from conversation.manager.ending import _Stalled, _Stop, _emit
    from conversation.manager.failed import lost as _lost
    from conversation.manager.say import _publish
    from conversation.types import MgrState
    why = due(conv, conv.clock.now_ms())
    if why is None:
        return
    r = conv.waiting
    text, steps, batch, _reason = r.parked
    conv.waiting, r.parked = None, None
    conv.current, conv.state = r, MgrState.RUNNING
    _emit(conv, "command", r, command="voice_wait_over", why=why)
    try:
        await _publish(conv, r, batch, text, steps, due=why)
    except _Stalled:
        await _lost(conv, r, "stalled")
    except _Stop as stop:
        r.said.append(("stopped", str(stop)))
    finally:
        if conv.current is r:
            conv.current = None
        if conv.state is MgrState.RUNNING:
            conv.state = MgrState.IDLE


# ── a reply waiting for its grace (the parked reply of a run in course) ─────────────────────────────────────────

def _unpark(conv) -> tuple:
    from conversation.types import MgrState
    r = conv.current
    parked, r.parked = r.parked, None
    conv.current = None
    if conv.state is MgrState.RUNNING:
        conv.state = MgrState.IDLE
    return r, parked


def drop_parked(conv) -> None:
    """A reply waiting for its grace meets an interrupt — his voice again, a new entry, a stop, the liveness: it takes
    effect as at any checkpoint, and the reply is never said."""
    from conversation.manager.ending import _Stalled, _Stop, _emit
    from conversation.manager.run import _checkpoint
    from conversation.manager.failed import owe as _owe
    r = conv.current
    if r is None or r.parked is None or r.interrupt is None:
        return
    if r.interrupt == "resumed" and r.parked[0] is not None:     # a READY reply: it waits for his voice, never redone
        text, steps, batch, _reason = r.parked
        r.interrupt, r.resumed_iv = None, None
        park(conv, r, batch, text, steps)
        return
    r, _parked = _unpark(conv)
    try:
        _checkpoint(conv, r)
    except _Stalled:                            # here, off any await: the line is owed, never dropped
        _owe(conv, r, "stalled")
        conv.inbox.account(list(r.batch_ids), "failed", conv.clock.now_ms())
        _emit(conv, "ended", r, outcome="failed", reason="stalled", said=False)
    except _Stop as stop:
        r.said.append(("stopped", str(stop)))   # the checkpoint already accounted the batch and said why


async def publish_parked(conv) -> bool:
    """At the end of its grace a waiting reply is published. False while it still waits."""
    from conversation.manager.ending import _Stalled, _Stop
    from conversation.manager.say import _hold, _listening, _publish, _resumed_voice, _silent
    from conversation.manager.failed import lost as _lost
    from conversation.types import MgrState
    r = conv.current
    if r is None or r.parked is None or conv.clock.now_ms() < r.publish_at:
        return r is None or r.parked is None
    r, (text, steps, batch, reason) = _unpark(conv)
    conv.current, conv.state = r, MgrState.RUNNING          # it publishes as the run in course
    try:
        if text is None:                                    # a silent close that waited its grace looks, as a reply
            waits = _resumed_voice(conv, r)                 # does right before sealing, for his voice open again
            if waits is not None:
                _hold(conv, r, *waits)
                raise _Stop()
            if not (r.reading is False and await _listening(conv, r, batch, steps)):
                _silent(conv, r, reason, conv.clock.now_ms())
        else:
            await _publish(conv, r, batch, text, steps)
    except _Stalled:
        await _lost(conv, r, "stalled")
    except _Stop as stop:
        r.said.append(("stopped", str(stop)))   # held right before sealing: the hold already said why
    finally:
        conv.current = None
        if conv.state is MgrState.RUNNING:
            conv.state = MgrState.IDLE
    return True


# ── an order his voice held (V2-941 Q2): it goes back to the inbox, keeps a row, and runs again with his words ──────

#: the mark each request of an order that outlived its run carries (`Book.attach`), with the order's key after it
ORDER = "order:"


def holds_order(conv, r) -> bool:
    """His voice held an act of this run: may its order go back to the inbox, to run again with his words? When it
    brings a request no order carries yet. A batch made only of an order's requests that is held again — the
    monologue's ceiling ran it while he still speaks — is told the hold as it was (`outbox.WHY`), never a loop."""
    marked = _orders(conv, r.requests)
    return any(req not in marked for req in r.requests)


def give_back(conv, r) -> None:
    """The run ends at its checkpoint and its reply is never written: its batch goes back to the inbox with its
    requests open, each marked with the order's key — his first whole entry, so the same order is the same row and
    its effects keep their ids — and the host keeps the order's row (`Tasks.order`, `held`)."""
    from conversation.manager.ending import _emit
    key = order_key(r)
    with conv.book.tx() as b:
        for req in r.requests:
            if b.get(req) is not None:
                b.attach(req, ORDER + key, decided_by="id")
    conv.inbox.requeue(list(r.batch_ids))
    r.requeued = True
    _tasks(conv, key, "held", words=" ".join(_his(r))[:2000], env_ids=tuple(r.batch_ids),
           lives_ms=conv.cfg.liveness_ms + conv.cfg.monologue_max_ms)
    _emit(conv, "held", r, waits_for="his_words", order=key)


def order_key(r) -> str:
    from conversation.gateway import authority as A
    first = A.trigger(r.ctx)
    return first.id if first is not None else (r.requests[0] if r.requests else r.run_id)


def order_of(conv, r) -> str:
    """The order this batch carries again (one of its requests is marked), or ""."""
    return next(iter(_orders(conv, r.requests).values()), "")


def resume(conv, r, key: str) -> None:
    """The order runs again: its row starts, and what it already did is read from the BOOK (the effects of its trigger,
    `done_for`) as steps it took — never redone, a repeat is the same row."""
    from conversation.gateway import authority as A
    from conversation.ports import ToolCall, ToolResult
    _tasks(conv, key, "start", lives_ms=conv.cfg.liveness_ms + conv.cfg.monologue_max_ms)
    first = A.trigger(r.ctx)
    for i, e in enumerate(conv.gw.done_for(first.id if first is not None else None)):
        ok = e["state"] not in ("rejected", "withdrawn")
        r.inherited.append((ToolCall(f"done_{i}", str(e["tool"]), dict(e["args"] or {})),
                            ToolResult("ok" if ok else "refused", data={**{k: v for k, v in e.items() if k not in (
                                "id", "tool", "args")}, "repeat": True})))


def closed(conv, row: dict, to: str, reason: str | None) -> None:
    """The ONE place an order's row ends: when the last open request it marks closes. Told → `done`; silent (his
    stop, a cancel, not his) → `cancelled`; failed or recovered (stalled, a provider) → `failed`."""
    key = next((a[len(ORDER):] for a in row.get("attached") or () if str(a).startswith(ORDER)), "")
    if not key or any(k == key for k in _orders(conv, None).values()):
        return
    end = {"answered": "done", "silent": "cancelled"}.get(to, "failed")
    _tasks(conv, key, end, why=str(reason or to))


def cancel_order(conv, key: str, env_ids: tuple = ()) -> int:
    """His cancel of an order's row: its entries still waiting are accounted silent and its requests close
    `cancelled`; a run carrying it now is cancelled at its next checkpoint. Returns how many entries were dropped."""
    from conversation.manager.ending import close
    dropped = conv.inbox.drop_pending(conv.clock.now_ms(), ids=tuple(env_ids), reason="cancelled")
    mine = [req for req, k in _orders(conv, None).items() if k == key]
    cur = conv.current
    if cur is not None and set(cur.requests) & set(mine):
        cur.interrupt = "cancelled"
        return len(dropped)
    for req in mine:
        close(conv, req, "silent", "stopped", None, reason="cancelled")
    return len(dropped)


def _orders(conv, requests) -> dict:
    """Open requests (of `requests`, or all) → the key of the order each is marked with."""
    want = None if requests is None else set(requests)
    out = {}
    for _k, row in conv.store.view(conv.account).scan("items", ("open",)):
        if want is not None and row["id"] not in want:
            continue
        key = next((a[len(ORDER):] for a in row.get("attached") or () if str(a).startswith(ORDER)), "")
        if key:
            out[row["id"]] = key
    return out


def _tasks(conv, key: str, state: str, **kw) -> None:
    """The host's row of the order, through its port. Without the port the order still waits and is done."""
    port = getattr(getattr(conv, "tasks", None), "order", None)
    if port is None:
        return
    from conversation import guard
    try:
        guard.sync(conv.em, conv.cfg, "tasks", lambda: port(conv.account, key, state, **kw))
    except Exception as e:  # noqa: BLE001 — the row is his view of the order; its life is the inbox's, said
        from conversation.manager.ending import _emit
        _emit(conv, "command", None, command="order_row_unwritten", order=key, state=state, error=repr(e)[:160])
