"""nucleo/circuit/ — what «done» means for a request, owned in one place (V2-776 L3, refactor2710-02).

  · `verdict.py` — the one vocabulary a request ends in; `spec.py` — its end state (inline actions and errands);
  · `verify.py` — the readers of the product's truth; `harness.py` — the card-content goals a reply claims;
  · `ledger.py` — the durable task rows; `deliverable.py` — an errand opens only its deliverable;
  · here — the pulse and a worker's ending: re-verify every open spec, JUDGE an ending (never the worker's word),
    relaunch within the operator's bound (genesis `circuit.retries`), and say the VERDICT.

`None` (unreadable) is never failure and never opens a retry: the cure for unreadable is a readable widget, not a
guess. An ending that cannot be read is `unverifiable`, and the mouth says it as such.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from loguru import logger

from nucleo.circuit import breadth as _breadth
from nucleo.circuit import verdict as _verdict

_GENESIS = Path(__file__).resolve().parents[1] / "genesis.json"
RETRIES_DEFAULT = 3                 # «hemos probado dos o tres veces, no somos capaces» — the operator, 2026-09-29
CHECK_EVERY_S = 5.0                 # an open spec is read at most this often by the pulse
INLINE_GRACE_S = 20.0               # an inline action's end state is owed within this; past it, unmet is the verdict


# ── the bound is the operator's ────────────────────────────────────────────────────────────────────────────

def settings() -> dict:
    """`circuit` of genesis, with the per-install override (`<workspace>/config/circuit.json`) on top —
    the same two layers `style`, `consent` and `errands` use."""
    out: dict = {}
    try:
        out.update((json.loads(_GENESIS.read_text(encoding="utf-8")) or {}).get("circuit") or {})
    except Exception:  # noqa: BLE001
        pass
    try:
        from nucleo import workspace as _ws
        p = _ws.root() / "config" / "circuit.json"
        if p.exists():
            got = json.loads(p.read_text(encoding="utf-8")) or {}
            out.update({k: v for k, v in got.items() if not str(k).startswith("_")})
    except Exception:  # noqa: BLE001
        pass
    return {k: v for k, v in out.items() if not str(k).startswith("_")}


def retries() -> int:
    try:
        return max(0, int(settings().get("retries", RETRIES_DEFAULT)))
    except Exception:  # noqa: BLE001
        return RETRIES_DEFAULT


def receipt_waits() -> bool:
    """Does an act's receipt wait for its effect to be read back, and carry the verdict as `done`? `circuit.receipt_waits`
    of genesis, per install in circuit.json; anything but an explicit `false` is on."""
    return settings().get("receipt_waits", True) is not False


def confirm(entry: dict | None, wait_s: float | None = None) -> str:
    """An act's end state read back where it lives, waiting for it up to the one ack clock (`state_render.PENDING_S`):
    the verdict its receipt carries as `done`. `met` — read met (and settled here, so the pulse never says it again);
    `unverifiable` — nothing to read (no end state, or unreadable with no report awaited); `started` — asked and not
    seen yet when the clock ran out, a contrary reading included: `unmet` past the grace is the pulse's to decide, a
    premature «not done» is another untruth. Sleeps on the screens' one alarm (`screen_orders.wait`), never polls."""
    from nucleo.circuit import spec as _spec
    from widgets import screen_orders, state_render
    if not entry:
        return _verdict.UNVERIFIABLE.name
    if (ended := _verdict.of(entry.get("status"))) is not None and ended.ending:   # the door already wrote its ending
        return {_verdict.UNDECLARED: _verdict.UNVERIFIABLE, _verdict.CANNOT: _verdict.UNMET}.get(ended, ended).name   # one verdict, of the four
    deadline = time.time() + (state_render.PENDING_S if wait_s is None else max(0.0, float(wait_s)))
    while True:
        mark = screen_orders.heard()
        out = _spec.attest(entry)
        if out is True:
            if _spec._is_started(entry):
                settle(entry, verdict="met")
            return _verdict.MET.name
        if out is None and not entry.get("awaiting"):
            return _verdict.UNVERIFIABLE.name
        left = deadline - time.time()
        if left <= 0 or not screen_orders.wait(mark, left):
            return _verdict.STARTED.name


def receipt_done(entry: dict | None, ok: bool, wait_s: float | None = None) -> dict:
    """What an act's receipt says of its effect: `{"done": …}` (+ `missing` when unmet), read back by `confirm`; a door
    that refused it is `unmet`. {} with the switch off: the receipt as it was."""
    if not receipt_waits():
        return {}
    if not ok:
        from nucleo.circuit import verify as _verify
        missing = _verify.missing((entry or {}).get("done_when")) if entry else []
        return {"done": _verdict.UNMET.name, **({"missing": missing} if missing else {})}
    return {"done": confirm(entry, wait_s)}


def already_so(wid: str, action: str, payload: dict | None = None) -> bool:
    """Was the end state this act declares already true BEFORE it ran? Only a STATE it names (a field that `is` a
    value, present or absent) — never a change or a row, which an act always makes. The receipt then says `already`:
    asked to pause what is paused, the answer is that it was, not that it has just been done."""
    from nucleo.circuit import spec as _spec, verify as _verify
    if "::" in str(wid):
        return False
    try:
        tpl = _spec._fill(_spec.template_of(wid, action), dict(payload or {}))
        clauses = _verify._clauses(tpl)[1]
        if not clauses or any(_verify.kind_of(c) not in ("field", "desktop") or not (
                "is" in c or str(c.get("expect") or "").lower() in ("present", "absent")) for c in clauses):
            return False
        return _verify.check(tpl) is True
    except Exception as e:  # noqa: BLE001 — an unreadable state is not «already»
        logger.debug(f"already_so: {wid}:{action} unreadable: {e}")
        return False


def order_done(seqs, wait_s: float | None = None) -> dict:
    """What a screen order's receipt says (`screen_orders.outcome` of each of its `seqs`, waiting up to the ack clock in
    all): `met` when the screens did it or had nothing to do (`why`: it was already in front, it was not open), `unmet`
    when one refused it, `started` when one did not answer in time, `unverifiable` when the ledger holds none of it (seq
    0 or forgotten). Several orders (a close of all) are worth their worst. {} with the switch off."""
    if not receipt_waits():
        return {}
    from widgets import screen_orders, state_render
    seqs = [seqs] if isinstance(seqs, int) or seqs is None else list(seqs)
    deadline = time.time() + (state_render.PENDING_S if wait_s is None else max(0.0, float(wait_s)))
    got = [screen_orders.outcome(s, max(0.0, deadline - time.time())) if s else "unknown" for s in seqs or [None]]
    whys = [g.split(":", 1)[1] for g in got if g.startswith("noop:")]
    for bad, name in (("refused", _verdict.UNMET), ("unconfirmed", _verdict.STARTED), ("pending", _verdict.STARTED),
                      ("unknown", _verdict.UNVERIFIABLE)):
        if bad in got:
            return {"done": name.name, **({"why": bad} if bad == "refused" else {})}   # what he can be told
    return {"done": _verdict.MET.name, **({"why": whys[0]} if whys else {})}


# ── the pulse ──────────────────────────────────────────────────────────────────────────────────────────────

def tick(now: float | None = None) -> list[dict]:
    """Re-verify the open INLINE specs; a met one closes with its event. Returns what closed now. A worker row's spec
    is not read here: its verdict is attested once, at its ending (`close`). No voice: an inline action's refusal is
    said by the turn's own mouth (`turn/reply.of_op`), and a worker's ending speaks through `close`."""
    from nucleo.circuit import spec as _spec
    from widgets import effects as _fx
    now = time.time() if now is None else now
    closed: list[dict] = []
    for e in _spec.open_specs(now):
        if e.get("source") == "shown":
            continue                  # the harness's own goals (V2-776 M4): verified and expired by `harness.sweep`
        if e.get("task_id"):
            continue                  # a worker row's end state is attested once, at its ending (`close`), V2-852 T10
        if now - float(e.get("checked_at") or 0) < CHECK_EVERY_S:
            continue
        e["checked_at"] = now
        try:
            out = _spec.attest(e, now=now)
            if out is True:
                closed.append(e)
                settle(e, verdict="met", now=now)
                if not e.get("task_id") and _fx.leaves(str(e.get("widget") or ""), str(e.get("action") or "")):
                    _say_now(e, "", fact=_sent_fact(e), verdict="met")   # a worker's errand speaks through its own `close`   # V2-850: the mouth said «started»; the echo is «sent»
            elif relieved(e):                     # unmet or unreadable: its request row ends `cancelled`, in silence
                _spec.withdraw(e)
                if e.get("row"):
                    settle(row=str(e["row"]), state="cancelled", why="superseded", now=now)
            elif out is None and e.get("awaiting") == "no_ack" and not e.get("task_id") and _no_ack_due(e, now):
                settle(e, verdict="unverifiable", why="no_ack", now=now)
                closed.append(e)              # V2-884 A6: asked, never confirmed by the app — not done, not failed
            elif out is False and not e.get("task_id") and now - float(e.get("born") or now) >= INLINE_GRACE_S:
                if _fx.leaves(str(e.get("widget") or ""), str(e.get("action") or "")):
                    _settle_unconfirmed_send(e, now)
                elif _next_step(e, now):
                    continue                  # the app's declared next step runs; the same end state stays owed
                else:
                    _settle_unmet_inline(e, now)
                closed.append(e)
        except Exception as ex:  # noqa: BLE001
            logger.debug(f"circuit: attest skipped ({ex})")
    return closed


def _no_ack_due(e: dict, now: float) -> bool:
    """The app had its ack window (`state_render.PENDING_S`) from the act's birth and confirmed nothing, and its screen
    has said NOTHING since (a screen that speaks may still ack: it gets `INLINE_GRACE_S`, never a raised window)."""
    from nucleo.circuit import reported
    from widgets.state_render import PENDING_S
    age = now - float(e.get("born") or now)
    return age >= PENDING_S and (age >= INLINE_GRACE_S or not reported.spoke_since(e.get("done_when"), e.get("born")))


#: The row states a task ENDS in — the store's own (`memory.tasks_store.DONE_STATES`), never a second copy.
#: `circuit.settle` is their one writer, for every row (V2-851 §3b, node 7.91).
from nucleo.circuit.ledger import ENDINGS  # noqa: E402


from nucleo.circuit import ending as _ending  # noqa: E402 — the slot a non-met ending keeps, and how it is said
from nucleo.circuit.ending import ENDING, of as ending_of, relaunch_brief, words as _words  # noqa: E402,F401


def settle(entry: dict | None = None, *, row: str = "", verdict: str = "", state: str = "", outcome: str = "",
           now: float | None = None, extra: dict | None = None, why: str = "", by: str = "owner") -> None:
    """The ONE writer of an ending (`done|failed|cancelled`) for EVERY row — worker, inline, list, mirror — and of a
    spec entry's status. `state` defaults to the verdict's `row_state`; `extra` = more columns of the same write. A
    row that moves into its ending says so ONCE (`task_state`, writer named); a verdict adds its ONE `verdict`
    event. Six functions wrote endings before (V2-851 F0: >1 writer on 9 % of rows); they call this now."""
    v = _verdict.of(verdict) if verdict else None
    state = state or (v.row_state if v is not None and v.ending else "")
    if (verdict and (v is None or not v.ending)) or state not in ENDINGS:
        logger.warning(f"circuit: {verdict or state!r} is not an ending — nothing is settled with it")
        return
    why, by = _ending.vetted(why, by)
    now = time.time() if now is None else now
    try:
        if entry is not None and v is not None:
            entry["status"], entry["met_at"] = v.name, now
            if entry.get("task_id"):
                from nucleo.circuit import spec as _spec
                _spec.persist(entry["task_id"], entry)
        uid = str(row or (entry or {}).get("row") or "")
        if uid:
            _settle_row(uid, state, v, outcome, now, dict(extra or {}), (entry or {}).get("done_when"), why, by)
        elif entry is not None and v is not None:
            _verdict.emit(v, text=outcome, trace=str(entry.get("trace") or ""), source=str(entry.get("source") or ""))
    except Exception as e:  # noqa: BLE001 — a record that could not be written never breaks the turn
        logger.warning(f"circuit: could not settle {verdict or state} — {type(e).__name__}: {e}")


def _settle_row(uid: str, state: str, v, outcome: str, now: float, extra: dict, done_when=None, why: str = "",
                by: str = "owner") -> None:
    from nucleo.circuit import ledger as _ledger      # the row ends with the verdict, and a failed one never improves
    from nucleo.circuit.spec import owed as _spec_owed, withdrawn as _spec_withdrawn
    _ts = _ledger.store()
    row = _ts.task_get(uid)
    if row is None:
        return                                   # the fence: a row a reset deleted is not one to be closed
    if state == "done" and (owed := _spec_owed(uid, done_when)):   # INI-083 N2: whoever closes it, a row whose end state
        state, v, why = "failed", _verdict.UNMET, ""             # still owes its receipt is not done: it is UNFINISHED
                                                                 # (unless his no withdrew THAT receipt: `spec.withdrawn`)
        logger.info(f"circuit: {uid} closed done while {owed} — archived unfinished")
    elif state == "done" and _spec_withdrawn(uid, done_when):    # INI-083 N11: his no withdrew the end: the row ends
        no = declined(uid)                                     # as HIS decision, never as done (nor unfinished)
        state, v, why = "cancelled", _verdict.SKIPPED, "said_no"
        outcome = f"{_verdict.REASONS[why]}: {no.get('action') or 'the act'}"
    if v is not None and _verdict.keeps(row.get("verdict"), v.name):
        return                                   # a failed op in this request is not undone by a later good one
    from nucleo.events import stream as _stream    # a stream is not ended by one item's run: it rests (V2-851 F4)
    if _stream.rests(uid, state, outcome):
        return
    said = str(outcome or "")       # the result as its writer said it, whole; an old one never stands under a new ending
    moved = str(row.get("state") or "") != state
    if row.get("owner"):                         # a task of the queue ENDS by leaving it: its archive (INI-078 Q-2)
        from nucleo import queue
        if not queue.signal(uid, state, by=by, outcome=said):
            return
    else:
        _ts.task_patch(uid, state=state, outcome=said, **({"finished_at": int(now)} if moved else {}),
                       **({"verdict": v.name} if v is not None else {}), **extra)
    _ending.keep(uid, state, v or _verdict.of(extra.get("verdict")), done_when, why, by, now)   # a close names it in extra
    trace = str(row.get("trace_id") or "")
    from nucleo.circuit import progress as _progress   # the row's last move, beside its ending's own event
    _progress.changed(uid, "settle", row, harness=True)
    if moved:
        _state_event(uid, state, trace)
    if v is not None:
        _verdict.emit(v, text=said, trace=trace, uid=uid, row_kind=str(row.get("kind") or ""))


def _state_event(uid: str, state: str, trace: str) -> None:
    """The ending's own evidence: which row, which state, who wrote it (the battery's C5/C8 read it) — and the bus topic
    `task.ended` {task_id, state, trace}, the seam whoever owns what a row leaves behind (its card) subscribes to with
    a sink (V2-852 T11), so the circuit imports none of them. Never raises."""
    try:
        import bus
        bus.emit_sync("task.ended", {"task_id": uid, "state": state, **({"trace": trace} if trace else {})})
        from voice import observer
        observer.emit("task_state", f"📌 task {state} (settle)", role="system",
                      extra={"task_id": uid, "state": state, "writer": "settle", **({"trace": trace} if trace else {})})
    except Exception as e:  # noqa: BLE001 — an event that cannot be emitted never decides an ending
        logger.debug(f"circuit: task_state not emitted — {type(e).__name__}: {e}")


#: What he is told when a send's echo lands (V2-850). The turn said «I'll tell you when it's done» — the queue taking it
#: is no receipt (V2-847) — and measured on his engine (2026-11-04) the echo then closed in silence.
SENT = "Ya ha salido: el envío ha quedado confirmado."

def _sent_fact(e: dict) -> str:
    """The fact a landed send is said from. What left is the worker's to say (V2-931): it verified the outbox and
    names the words; the circuit's line only confirms the echo."""
    return SENT


#: What he is told when a send's echo never came within the grace (V2-847). Not «unmet»: the connector may still
#: deliver it, and a failure is told by the connector's own failure path the moment it happens.
UNCONFIRMED_SEND = "No me consta que haya salido: no ha llegado la confirmación del envío."


def _settle_unconfirmed_send(e: dict, now: float) -> None:
    """An act that LEAVES whose echo never landed within the grace: `unverifiable`, said ONCE and NOW — the turn may
    already have said «sent», and nobody saw it leave."""
    settle(e, verdict="unverifiable", why="no_send_echo", now=now)
    try:
        from nucleo.circuit import spec as _spec
        _spec._emit("🫥 spec: el envío no ha dado señal tras el plazo — se dice sin confirmar", e)
    except Exception:  # noqa: BLE001
        pass
    if not e.get("reported"):
        _say_now(e, "", fact=UNCONFIRMED_SEND, verdict="unverifiable")


def _say_now(e: dict, missing: str, *, fact: str = "", verdict: str = "unmet") -> bool:
    """V2-776 M3 — an op he ordered ended UNMET. The turn's reply had already streamed when the op landed (the turn
    never waits on a detached op), so whatever it said — «Done.», «There you go.» — he has not been told the truth.
    The repair is a spoken correction as soon as the verdict exists, composed in the agent's language; whether the
    reply «claimed» delivery is not asked, because reading that from its words is a phrase table (`claims_done`
    does not know «Done.») and the operator needs the truth either way. V2-851 F2: said by the out-of-turn mouth, as
    a line of the request's row (`task_id` = the row, once per line). Scheduled on the running loop; False when
    there is none — the row's verdict already holds it."""
    try:
        import asyncio
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return False

    async def _go():
        try:
            from nucleo.pulse import notices
            from nucleo.workers import spoken_delivery as _sd
            goal = str((e.get("turn") or {}).get("text") or e.get("text") or "")
            # Not `missing`: it names fields («youtube.videoId»), and demo pass 71 said «the YouTube video ID is still
            # set the way it was» to the operator. He needs what he asked for and that it did not happen.
            line = await _sd.line(goal, fact or "Lo que pidió no ha quedado hecho: la pantalla no lo muestra.",
                                  ok=verdict == "met", verdict=verdict, row=str(e.get("row") or ""))
            if line:
                row = str(e.get("row") or "")
                await notices.notify("circuito", line, task_id=row, key="" if row else f"circuit:{e.get('id')}:{verdict}",
                                     kind="info", detail={"asserts": {"spec": e.get("id"), "row": row, "is": verdict}})   # re-read before said
        except Exception as ex:  # noqa: BLE001
            logger.debug(f"circuit: spoken correction failed ({ex})")
    loop.create_task(_go())
    return True


def _told_by_the_app(e: dict) -> bool:
    """The card itself reported, after this act was born, that it did not happen, and that tell stands (a withdrawn
    one does not count): he heard the truth from it — a blocked sound, a refused video — so the circuit's correction
    would be the same fact said twice (V2-884: the end states read the report the tell is derived from)."""
    try:
        from widgets import late_report
        return bool(e.get("widget")) and late_report.falsified_since(str(e["widget"]), float(e.get("born") or 0))
    except Exception as ex:  # noqa: BLE001 — unreadable: the correction is said as before
        logger.debug(f"circuit: late tell unread ({ex})")
        return False


def _made_good_later(e: dict) -> bool:
    """A later write of the SAME card action landed after this one was born — the retry that made it good (refactor2710-99:
    «I couldn't set that Wednesday reminder» said after the reminder was set by the next attempt). Said on the timeline."""
    try:
        from nucleo.circuit import served_writes
        if not (e.get("widget") and e.get("action")
                and served_writes.landed_since(e["widget"], e["action"], float(e.get("born") or 0))):
            return False
        from nucleo.circuit import spec as _spec
        _spec._emit("↪️ spec: superada por una escritura posterior de la misma acción — no se corrige", e)
        return True
    except Exception as ex:  # noqa: BLE001 — unreadable: the correction is said as before
        logger.debug(f"circuit: made-good check skipped ({ex})")
        return False


def relieved(e: dict) -> bool:
    """A later order of his, in another turn, that starts or stops the card's output (its producer's `produce` and
    `suspend`; a stop's suspension included) landed: he moved on, so it is neither retried nor corrected (C03: the
    declared next step of `play` put the song back after «Parado»). A volume change relieves nothing."""
    from nucleo.circuit import served_writes
    from widgets import producers
    sp = producers.spec(str(e.get("widget") or "")) or {}
    return bool(sp) and served_writes.ordered_since(e.get("widget"), float(e.get("asked") or e.get("born") or 0),
                                                    e.get("trace"), {*sp["produce"], sp["suspend"]})


#: How many declared next steps one end state may run before it is settled unmet and said.
MAX_STEPS = 3


def _render_step(value, payload: dict):
    """A step's payload value: «{key}» alone is the original payload's value (any type), «{key}» inside text is
    replaced by its text, anything else is a literal."""
    if isinstance(value, str):
        if value.startswith("{") and value.endswith("}") and value.count("{") == 1:
            return payload.get(value[1:-1].rstrip("?"), "")
        out = value
        for k, v in (payload or {}).items():
            out = out.replace("{" + str(k) + "}", str(v))
        return out
    if isinstance(value, dict):
        return {k: _render_step(v, payload) for k, v in value.items()}
    return value


def _next_step(e: dict, now: float) -> bool:
    """ITERATE until the end state is met (operator, 2026-11-08: «si falla el primer intento, tiene que iterar hasta
    que el arnés se cumpla»). The app DECLARES what to try next when an action's end state is not met
    (`actions.<a>.on_unmet: [{action, payload}]` in its manifest — the next provider, a wider search); the circuit
    runs the next one through the same funnel as a tap, at most `MAX_STEPS`, and only then settles unmet. Nothing
    is guessed here: an action that declares no step is settled as before. True when a step was started."""
    try:
        from widgets import runtime as _rt
        wid, action = str(e.get("widget") or ""), str(e.get("action") or "")
        steps = (((_rt.get(wid) or {}).get("actions") or {}).get(action) or {}).get("on_unmet") or []
        i = int(e.get("step") or 0)
        if not isinstance(steps, list) or i >= min(len(steps), MAX_STEPS):
            return False
        step = steps[i] if isinstance(steps[i], dict) else {}
        nxt = str(step.get("action") or "").strip()
        if not nxt:
            return False
        need = [v[1:-1] for v in (step.get("payload") or {}).values() if isinstance(v, str) and v[:1] == "{" and v[-1:] == "}"]
        if any(k[-1:] != "?" and not str((e.get("payload") or {}).get(k) or "").strip() for k in need):
            return False                   # a step without a «{key}» it needs (a resume with no words) is not a retry
        payload = _render_step(step.get("payload") or {}, e.get("payload") or {})
        e.setdefault("asked", e.get("born") or now)   # when HE asked: a later order of his relieves it from then
        e["step"], e["born"], e["tries"] = i + 1, now, int(e.get("tries") or 0) + 1
        import asyncio
        from nucleo.circuit import served_writes
        from widgets import server_api
        mark = served_writes.STEP.set(True)  # the step's write is this order's retry, never a later order of his
        try:
            asyncio.get_running_loop().create_task(server_api.brain_action(wid, nxt, payload))
        except RuntimeError:               # no running loop (a test, a thread): run it here
            asyncio.run(server_api.brain_action(wid, nxt, payload))
        finally:
            served_writes.STEP.reset(mark)
        from nucleo.circuit import spec as _spec
        _spec._emit("🔁 spec: sin cumplir → el siguiente paso que declara la app", e,
                    step=f"{wid}:{nxt}", tries=e["tries"])
        return True
    except Exception as ex:  # noqa: BLE001 — a step that cannot start leaves the verdict as before
        logger.debug(f"circuit: next step not started ({ex})")
        return False


def _settle_unmet_inline(e: dict, now: float) -> None:
    """An inline action whose declared end state never came true: the verdict is `unmet`, said ONCE.

    Audit 2026-09-30 (passes 62-69): `tick` closed only met specs, so an unmet one was re-read every 5 s until its
    30-min TTL — 1095 «sin cumplir todavía» events for one `play_result` whose video never changed (pass 69, V2) —
    and nobody retried, asked or spoke. The circuit saw the failure and had no consumer. No automatic retry here:
    an inline op may have side effects, and the model that fired it is the one that can correct it. The next reply
    reads the row's verdict, so it cannot say «done» over it."""
    from nucleo.circuit import verify as _verify
    missing = "; ".join(_verify.missing(e.get("done_when"), now)) or "the declared end state does not hold"
    settle(e, verdict="unmet", outcome=missing, now=now)
    try:
        from nucleo.circuit import spec as _spec
        _spec._emit("❌ spec: SIN cumplir tras el plazo — se le dice al modelo", e, missing=missing[:300])
    except Exception:  # noqa: BLE001
        pass
    if e.get("reported") or not still_owed(e):
        return                               # the turn's own mouth said why it was refused, or it is no longer his
    _say_now(e, missing)                     # he ordered it and it did not happen: said NOW, on its row (re-read there)


def still_owed(e: dict, verdict: str = "unmet", *, by_the_app: bool = False) -> bool:
    """Is a line that says this act's end state is `verdict` still his to hear, read NOW? Not when a later order of
    his changed it (`relieved`); for a line that says it did NOT happen, not when a later write of the same action
    made it good, nor when the app's own tell already said it (unless the line IS that tell, `by_the_app`); and not
    when the end state reads against the line now (unmet said, met now; met said, unmet now). Unreadable → owed:
    the line is said as before, never dropped on a guess."""
    from nucleo.circuit import spec as _spec
    if relieved(e):
        return False
    if verdict != "met" and (_made_good_later(e) or (not by_the_app and _told_by_the_app(e))):
        return False
    return _spec.attest(e) is not (verdict != "met")


def still_owed_by(asserts: dict | None) -> bool:
    """`still_owed` for what a notice asserts (`spec.asserting`): its end state found by id; gone or none → owed."""
    if (asserts or {}).get("widget"):   # an app's late tell with no end state: owed until its card reports the contrary
        return not __import__("widgets.late_report", fromlist=["_"]).contradicted(asserts["widget"], asserts.get("at"))
    from nucleo.circuit import spec as _spec
    e = _spec.by_id(str((asserts or {}).get("spec") or ""))
    return True if e is None else still_owed(e, str(asserts.get("is") or "unmet"), by_the_app=bool(asserts.get("tell")))


# ── the ending of a worker ─────────────────────────────────────────────────────────────────────────────────

def _entry_for(rec):
    from nucleo.circuit import spec as _spec
    uid = str(getattr(rec, "uid", "") or "")
    for e in _spec.open_specs():
        if uid and e.get("task_id") == uid:
            return e
    return None


def _emit(rec, verdict: str, *, missing: str = "", tries: int = 0) -> None:
    try:
        from nucleo.circuit import verify as _verify
        from voice.observer import emit
        label = {"met": "✅ circuito: estado final CUMPLIDO y verificado",
                 "started": "🔁 circuito: sin cumplir → relanzada con lo que falta",
                 "unmet": "❌ circuito: sin cumplir y sin más intentos — se dice lo que falta",
                 "unverifiable": "🫥 circuito: no verificable — se entrega como NO comprobado",
                 "undeclared": "🤷 circuito: sin condición declarada — no se afirma nada",
                 "skipped": "⏭ circuito: no se juzga (cancelada o relevada)"}.get(verdict, verdict)
        emit("task", label,
             text=_verify.describe(getattr(rec, "done_when", None)) or str(getattr(rec, "goal", "") or "")[:120],
             extra={"id": getattr(rec, "task_id", ""), "uid": getattr(rec, "uid", ""), "verdict": verdict,
                    "tries": tries, "missing": missing[:300], "cat": "circuit"})
    except Exception:  # noqa: BLE001
        pass


def verdict_of(rec, now: float | None = None) -> tuple[str, str]:
    """(verdict, what is missing) for a record, with NO side effects — read by its ending (`close`) and by the
    spoken delivery, so the operator hears the end state."""
    from nucleo.circuit import verify as _verify
    dw = getattr(rec, "done_when", None) or {}
    if not dw:
        # Demo pass 62, T1: a trip plan's end state is the REPORT — nothing a widget attests — and «unverifiable»
        # made the delivery say «I couldn't verify the prices myself». An errand whose spec could not be written is
        # one whose result is its words: undeclared. «Unverifiable» is a DECLARED clause the product cannot read.
        return "undeclared", ""
    try:
        from nucleo.circuit import spec as _spec
        dw = _spec.bind_sheet(dw, getattr(rec, "sheet", ""))
    except Exception:  # noqa: BLE001
        pass
    if (owed := _spec.receipt_owed(str(getattr(rec, "uid", "") or ""), dw)):   # the receipt its end state declares
        return "unmet", owed
    if (by := _spec.by_receipt(str(getattr(rec, "uid", "") or ""), dw)) is not None:   # …which rules what it measured
        return by
    try:
        met = _verify.check(dw, now)
    except Exception:  # noqa: BLE001
        met = None
    if met is True and not dw.get(_spec.RECEIPT):
        from nucleo.circuit import continuation as _cont
        met = None if _cont.met_at_birth(rec) else met     # already true when its commission was born (V2-835)
    if met is True:
        return "met", ""
    if met is None:
        return "unverifiable", ""
    return "unmet", "; ".join(_verify.missing(dw, now)) or "the declared end state does not hold"


def close(rec, relay_cap: int) -> str:
    """Judge a worker's ending against its spec and act on it. Returns the verdict; mutates `rec` (`ok`,
    `result_summary`, `handoff`, `verdict`). Never raises.

    The shape `workers/goal.py` had, with the bound made explicit and its own: `tries` lives on the spec
    (persisted on the task row), `genesis.circuit.retries` says how many, and a record that already spent its
    retry (`goal_retried`, the legacy flag a relay carries) counts as one try spent."""
    try:
        return _close(rec, relay_cap)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"circuit: could not judge the ending of {getattr(rec, 'task_id', '?')}: {e}")
        # the verdict it returns is the one the row and the memory gate read: «done» only for what the worker said
        # it delivered, a failure stays one (`undeclared`'s own words are «It is done.»)
        v = "undeclared" if bool(getattr(rec, "ok", False)) else "unmet"
        if not str(getattr(rec, "verdict", "") or ""):
            rec.verdict = v
        return v


#: The task artefact slot that records his «no» to the act a task asked about (V2-857).
DECLINED_SLOT = "declined"


def declined(uid: str) -> dict:
    """His «no» to the act the task on row `uid` asked about, or {} — the decision that ends the act's goal."""
    try:
        from nucleo.circuit import ledger as _ledger
        got = _ledger.store().artifact_get(str(uid or ""), DECLINED_SLOT) if uid else None
        return got if isinstance(got, dict) else {}
    except Exception as e:  # noqa: BLE001
        logger.debug(f"circuit: declined unreadable — {e!r}")
        return {}


def _close(rec, relay_cap: int) -> str:
    from nucleo.circuit import spec as _spec
    if getattr(rec, "status", "") == "cancelled" or getattr(rec, "handoff", "") or getattr(rec, "parked", False):
        rec.verdict = "skipped"          # stopped, relayed, or its row waits: this ending is not the task's
        return "skipped"
    if (no := declined(str(getattr(rec, "uid", "") or ""))):
        # He said NO to the act this task asked about (live 2026-11-06: «no, no lo mandes» → the goal «the message
        # appears as sent» read unmet → relaunched → the new worker set out to send it again and asked again). His no
        # is the task's decision, never a shortfall to retry.
        rec.verdict = "skipped"
        _emit(rec, "skipped", missing=f"he declined {no.get('action') or 'the act'}")
        return "skipped"
    if __import__("nucleo.request.send_receipt", fromlist=["x"]).owns_the_verdict(str(getattr(rec, "uid", "") or "")):
        rec.result_summary = ""      # …and the final line is the receipt's: the session's own closing words are not said
        rec.verdict = "skipped"      # its send is followed to the connector's receipt: THAT is the verdict, and it ends
        _emit(rec, "skipped", missing="the send's receipt is this task's verdict")   # the row — never a relaunch
        return "skipped"
    # V2-953 #6: an act this task kept for LATER is its delivery — the task for later's row holds it now; read as its
    # end state unmet, a relaunch would park it again or, worse, do it now (measured on a sandbox: both)
    parked = __import__("nucleo.circuit.later", fromlist=["x"]).parked_by(str(getattr(rec, "uid", "") or ""),
                                                                           float(getattr(rec, "started", 0) or 0))
    verdict, missing = ("met", "") if parked else verdict_of(rec)
    entry = _entry_for(rec)
    tries = int((entry or {}).get("tries") or 0) + (1 if getattr(rec, "goal_retried", False) else 0)
    # An INFERRED spec is the model's guess at the end state, never the operator's words (demo pass 64: the INIT list
    # was given «contactos.contacts[title~=Richard]»). A guess may say «unverified»; it may never relaunch an errand
    # — a relaunch repeats side effects — nor tell him the errand failed.
    _src_entry = entry or _spec.of_task(str(getattr(rec, "uid", "") or "")) or {}
    if verdict == "unmet" and "inferred" in str(_src_entry.get("source") or ""):
        verdict, missing = "unverifiable", ""
    # V2-840 H2 — the brief's own target is part of the end state: a model judged the shortfall NOT enough.
    gap = _breadth.another_round(rec) if verdict in ("met", "unverifiable", "undeclared") and not parked else ""
    from nucleo.workers.relay import tries_left     # the row's ONE count of relaunches against the ONE cap
    if gap and tries_left(rec, tries):
        verdict, missing = "unmet", gap
    elif verdict in ("met", "unverifiable", "undeclared"):
        gap = ""
        # INI-071 B3 — …and so is what the errand DELIVERED: a search that found nothing satisfies a card's end state
        # («the query is on the page») and still handed over nothing. Read AFTER the target's gap, which carries the
        # judge's next step and the brief to resume; empty is a shortfall, never `met`.
        if not parked and (empty := _breadth.delivered_nothing(rec)):
            verdict, missing = "unmet", empty
        else:
            _breadth.note_delivery(rec)        # a short delivery says why on the sheet — never held back
    told = __import__("nucleo.workers.spoken_delivery", fromlist=["x"]).told(str(getattr(rec, "uid", "") or ""))
    rec.result_summary = told if told and verdict != "unmet" else rec.result_summary   # N9: its receipt's sentence
    if verdict == "unmet":
        if tries_left(rec, tries):
            # ITERATE — carrying WHAT IS MISSING, so the relaunch starts from the gap instead of from zero.
            rec.goal_retried = True
            try:
                from nucleo.runtime_ids import errand_key   # V2-868: the brief's key is the row's
                from nucleo.workers.relay import relaunch   # the one relauncher: the same row, what it already passed
                relaunch(rec, "goal_unmet", request=relaunch_brief(rec.goal, missing), done_when=dict(rec.done_when),
                    **({"resume": {"brief_task": errand_key(rec)}} if gap else {}))
                rec.result_summary = ""            # no delivery: the relay takes it over, without noise
                rec.ok = False
                rec.handoff = f"objetivo sin cumplir → retomada ({missing[:80]})"
                verdict = "started"                # a relaunch is a new start (tries ≥ 1)
                if entry is not None:
                    entry["tries"] = tries + 1
                    _spec.persist(entry["task_id"], entry)
                logger.warning(f"worker[{rec.task_id}]: objetivo SIN cumplir → relanzada ({tries + 1}/{retries()}) · {missing}")
            except Exception as e:  # noqa: BLE001
                logger.warning(f"worker[{rec.task_id}]: no pude relanzar por objetivo: {e}")
                rec.ok = False
                verdict = "unmet"
        else:
            # No budget left: the operator hears the TRUTH — an errand nobody could finish is never delivered
            # as a finished one, and what it DID achieve is not thrown away. What is still undone is the row's
            # ending (`circuit.ENDING`), read by whoever reads the row — never glued into what is said.
            rec.ok = False
            rec.result_summary = " ".join(x for x in (_words("circuit.gave_up"), told or rec.result_summary.strip()) if x)
            verdict = "unmet"                      # no tries left: what was «gave_up» (tries_left = 0)
            # …and ONE question, once (the operator, 2026-09-29: «acabar de definir mejor la request… después de
            # cada iteración»): the relaunch is PARKED on his answer through the confirm-gate's own register, so
            # his «sí» — with whatever he adds — is what launches it, and silence lets it expire.
            if entry is not None:
                entry["tries_left"] = 0
                if bool(settings().get("ask_on_give_up", True)) and not entry.get("asked"):
                    if _park_retry(rec, missing):
                        entry["asked"] = True
                        rec.result_summary += " " + _words("circuit.retry_question")
    rec.verdict = verdict
    _emit(rec, verdict, missing=missing, tries=tries)
    _v = _verdict.of(verdict)   # EVERY ending closes its entry, or the pulse re-reads it for its TTL (T-19 R6)
    if entry is not None and (verdict == "unmet" or (_v and _v.ending and _verdict.of(entry.get("status")) is _verdict.STARTED)):
        settle(entry, verdict=verdict, outcome=rec.result_summary)   # the entry, persisted, and its one verdict event
    else:
        _verdict.emit(_verdict.of(verdict) or _verdict.UNDECLARED, text=missing,
                      trace=str(getattr(rec, "trace_id", "") or ""), uid=str(getattr(rec, "uid", "") or ""), tries=tries)
    return verdict




def _park_retry(rec, missing: str) -> bool:
    try:
        from nucleo.dispatch import confirm as _dc
        _dc.remember_offer(
            relaunch_brief(rec.goal, missing),
            context={"src": "goal_unmet", "kind": rec.kind, "trace": rec.trace_id,
                     **__import__("nucleo.workers.relay", fromlist=["x"]).playbook_kept(rec),
                     "sheet": str(getattr(rec, "sheet", "") or ""), "surface": str(getattr(rec, "surface", "") or ""),
                     "done_when": dict(rec.done_when), "depth": int(rec.depth or 0),
                     "task_uid": str(getattr(rec, "uid", "") or "")},
            question=f"{_words('circuit.gave_up')} {_words('circuit.retry_question')}")
        return True
    except Exception as e:  # noqa: BLE001
        logger.debug(f"circuit: could not park the retry: {e}")
        return False


# ── the mouth ──────────────────────────────────────────────────────────────────────────────────────────────

def outcome_line(verdict: str, ok: bool) -> str:
    """The outcome sentence the spoken delivery is built on — the verdict's, never the worker's `ok`."""
    v = _verdict.of(verdict)
    if v is not None and v.instruction:
        return v.instruction
    return "It is done." if ok else "It could not be completed."


def voice_rules_line() -> str:
    """The operator's standing rules for how the assistant speaks (scope `voice`), so a delivery composed off
    the turn obeys them like a turn does — `proactive.notify` never read them."""
    try:
        import rules.notes as _rnotes
        rs = _rnotes.for_surface("voice")                        # V2-806: rows of the rules table
        if not rs:
            return ""
        return "The person's standing rules for how you speak, which you obey: " + " · ".join(str(r)[:160] for r in rs[:6])
    except Exception:  # noqa: BLE001
        return ""

# ── an errand opens only its DELIVERABLE on his screen (V2-822; was `deliverable_gate.py`) ──────────────────────
# A worker's `show_widget` was a free door to any card: when the errand's surface names its card (the results sheet
# for a list, the document for a report, the viewer for pictures), a show of any OTHER card is refused, with the way
# through — read it without opening it, deliver into the deliverable. An errand that delivers no card opens nothing;
# one that builds or fills a card of his opens that card. Reading, writing and closing are never refused.

def not_the_deliverable(rec, wid: str) -> str | None:
    """None when an errand may show `wid` (it IS or carries the deliverable), else its deliverable card ("" = none).
    The ONE licence of an errand's show (refactor2710-15): the Request's surface, never the worker's words."""
    from nucleo import surfaces
    surface = str(getattr(rec, "surface", "") or "")
    own = surfaces.deliverable_card(surface)
    wid = str(wid or "").split("::", 1)[0].strip().lower()
    if not wid or wid in _end_state_cards(rec):
        return None
    if surfaces.delivers_no_card(surface):
        return ""
    return None if (not own or wid == own) else own


def errand_of(src: str):
    """The errand a canvas act comes from (`worker:<task>`, or `sheet:<sheet>` its search fills), else None."""
    kind, _, ref = str(src or "").partition(":")
    if not ref:
        return None
    from nucleo.dispatch import registry
    if kind == "worker":
        return registry.get_record(ref)
    if kind == "sheet":
        from nucleo import dispatch as _d
        return next((r for r in _d._SESSIONS.values() if str(getattr(r, "sheet", "") or "") == ref), None)
    return None


def a_step_not_a_show(src: str, wid: str, *, emit=None) -> bool:
    """True when an errand's show is one of its STEPS, not its deliverable: told as a `step`, nothing opens."""
    try:
        rec = errand_of(src)
        if rec is None or (own := not_the_deliverable(rec, wid)) is None:
            return False
        if emit is None:
            from voice.observer import emit
        task = str(getattr(rec, "task_id", "") or "")
        emit("step", "↳ a step of the errand, kept off his screen", role="system",
             extra={"id": wid, "deliverable": own, "task": task, "src": src})
        return True
    except Exception as e:  # noqa: BLE001 — an unreadable errand never hides a card: the show goes on
        __import__("logging").getLogger(__name__).debug("deliverable licence unreadable: %s", e)
        return False


def refused(rec, action: str, payload: dict) -> str:
    """Why this `show_widget` is refused ("" = let it through), said to the worker with the way through."""
    if action != "show_widget" or not isinstance(payload, dict):
        return ""
    wid = str(payload.get("id") or payload.get("widget_id") or "").split("::", 1)[0].strip().lower()
    if (own := not_the_deliverable(rec, wid)) is None:
        return ""
    _refusal_event(rec, wid, own)
    if not own:
        return (f"this errand delivers no widget — its result is told (or simply done), so it opens nothing on his "
                f"screen and «{wid}» stays closed. Read it with read_widget (nothing opens) and report your result.")
    return (f"this errand's deliverable is the «{own}» widget, and it is the only widget the errand opens on his screen — "
            f"«{wid}» stays closed. Read it with read_widget (nothing opens) and deliver your result into «{own}».")


def _end_state_cards(rec) -> set:
    """The cards the errand's own END STATE names (`done_when` clauses): when what he asked for is a state of a card
    (the player playing, a row on his list), that card IS the deliverable even if the result is also told."""
    try:
        from nucleo.circuit import verify
        _mode, clauses = verify._clauses(getattr(rec, "done_when", None) or {})
        return {str(c.get("widget") or "").split("::", 1)[0].strip().lower() for c in clauses if c.get("widget")}
    except Exception:  # noqa: BLE001 — an unreadable end state names no card
        return set()


def _refusal_event(rec, wid: str, own: str) -> None:
    try:
        from voice.observer import emit
        emit("widget", "🚫 an app that is not the deliverable stays closed", role="system",
             extra={"id": wid, "deliverable": own, "task": str(getattr(rec, "task_id", "") or "")})
    except Exception as e:  # noqa: BLE001 — an event that cannot be emitted never blocks the bridge
        __import__("logging").getLogger(__name__).debug("deliverable gate emit failed: %s", e)
