"""nucleo/circuit/spec.py — a request is born with its END STATE (V2-776 L1).

Nothing knew what «done» meant for a request (demo pass 60, B1: a wallpaper search whose end state — the desktop
wallpaper has changed — was written nowhere, so the next order completed as a choice on the wrong sheet).

## The split (principles.md, the Brain Worker doctrine §2)

**The model writes the CONTENT of the spec; the engine owns the grammar, the check, the bound and the report.**
The same shape `party.py` has — one JSON, the engine executes — applied to endings. `workers/goal.py` already
said so; this makes it the door instead of the exception:

  · an INLINE widget action carries its postcondition in the widget's manifest (`actions.<a>.done_when`, a
    template over its payload) — the one place rails belong — rendered at the one door every data-op crosses;
  · an ESCALATION carries the spec the model wrote in the escalate call (`done_when`), in `verify.py`'s grammar;
    when it wrote none, the errand is asked for it once (`infer`, a model call the size of the errand namer) —
    «acabar de definir la request al principio» — and marked UNVERIFIABLE when nothing readable comes back;
  · the turn's own verdict (`end_state`, one more question of the brief) names which attestable end state the
    phrase implies, and a verdict COMPLETION is refused when the action it would fire attests a different one
    (B2: `results:choose` cannot attest `desktop:wallpaper`).

Unreadable is NEVER failure (V2-660, kept verbatim). A spec the engine cannot read says so and stays out of
every retry loop; the cure for unreadable is a readable widget (L2), never a guess.

## The ledger

RAM (`_OPEN`, bounded, 30 min) for the turn and the pulse; the `tasks` row's `spec` artifact for an errand,
so a restart does not lose what «done» meant. L3 makes the pulse re-verify this ledger and close on it.
"""
from __future__ import annotations

import copy
import json
import re
import time

from loguru import logger
from nucleo.circuit import baseline as _baseline
from nucleo.circuit import continuation as _cont

TEMPLATE_KEY = "done_when"          # in a manifest action spec
END_KEY = "end_state"               # the brief question
ARTIFACT_SLOT = "spec"
PLAYBOOK = "playbook"               # the source of an end state its playbook declared: the worker never replaces it
TTL_S = 1800.0
_MAX = 24
_OPEN: list[dict] = []
_PLACEHOLDER = re.compile(r"^\{([a-zA-Z_][a-zA-Z0-9_]*)(\?)?\}$")


# ── templates: what a widget action declares it leaves true ───────────────────────────────────────────────

def _manifest(wid: str) -> dict:
    try:
        from widgets import runtime
        return runtime.get(str(wid or "").split("::", 1)[0].strip().lower()) or {}
    except Exception:  # noqa: BLE001
        return {}


def template_of(wid: str, action: str) -> dict | None:
    """The `done_when` template the widget declares for this action, or None."""
    spec = ((_manifest(wid).get("actions") or {}).get(str(action or "").strip()))
    tpl = spec.get(TEMPLATE_KEY) if isinstance(spec, dict) else None
    return copy.deepcopy(tpl) if isinstance(tpl, (dict, list)) else None


def door_only(tpl) -> bool:
    """Does this end state take the act's own door as its truth (`{"door": …, "reads": …}`, alone): a read whose answer
    is the product, met when it answered. Mixed with other clauses it is no such thing."""
    return isinstance(tpl, dict) and "door" in tpl and set(tpl) <= {"door", "reads"}


def reads_screen(tpl) -> bool:
    """Is this end state read on the SCREEN (a `report.*` field the card's surface reports)? Such an act can only be
    confirmed with its card on screen."""
    from nucleo.circuit import reported, verify
    return any(reported.field_of(c) for c in verify._clauses(tpl)[1]) if tpl else False


def _fill(node, payload: dict):
    """Placeholders `{key}` are the payload's values; `{key?}` is dropped (with its key) when absent. A required
    placeholder with no value makes the whole template unrenderable → None (unverifiable, never a guess)."""
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            if isinstance(v, str) and (m := _PLACEHOLDER.match(v)):
                key, optional = m.group(1), bool(m.group(2))
                val = payload.get(key)
                if isinstance(val, (list, tuple)) and val and all(isinstance(x, (str, int, float)) for x in val):
                    val = ", ".join(str(x) for x in val)   # several plain values are told as one, as the row keeps them
                if val in (None, "") or isinstance(val, (dict, list)):
                    if optional:
                        continue
                    return None
                if k.endswith("~") and isinstance(val, str):   # pass 118 E3: «Quinn (quinn@example.com)» is Quinn
                    val = re.sub(r"\s*[(<][^)>]*[)>]\s*$", "", val).strip() or val
                out[k] = val
            else:
                got = _fill(v, payload)
                if got is None and v is not None:
                    return None
                out[k] = got
        return out
    if isinstance(node, list):
        out = [_fill(v, payload) for v in node]
        return None if any(got is None and v is not None for got, v in zip(out, node)) else out
    return node


#: Cards whose content lives in per-errand INSTANCES (`<base>::<sheet>`): a clause naming the bare base reads an
#: empty card (demo pass 64: «results.empty = false» read bare `results` while the monitors sat on
#: `results::135b0e-ls1`, so a delivered hunt was judged unmet and relaunched).
SHEET_CARDS = ("results",)


def bind_sheet(done_when, sheet: str):
    """`done_when` with every clause on a sheet card bound to the errand's own sheet. Pure; never raises."""
    sheet = str(sheet or "").strip()
    if not sheet or not isinstance(done_when, (dict, list)):
        return done_when
    import copy
    dw = copy.deepcopy(done_when)
    from nucleo.circuit import verify as _verify
    _mode, clauses = _verify._clauses(dw)
    for c in clauses:
        for key in ("widget", "canvas"):
            w = str(c.get(key) or "").strip()
            if w in SHEET_CARDS:
                c[key] = f"{w}::{sheet}"
    return dw


def _picked(wid: str, action: str, payload: dict | None, filled):
    """A pick that carried the request's condition (`where`, INI-090 S5) is done only on a row that meets it: the
    declared end state gains one clause — the row the card reports it acts on (`picks.acted`) is in the collection
    AND meets the condition. Without a condition, or with nothing reported to read, the end state stays as declared."""
    from widgets import rows as _rows
    decl, where = _rows.picks(wid, action), (payload or {}).get("where")
    if not filled or not decl.get("acted") or not isinstance(where, dict) or not where:
        return filled
    from nucleo.circuit import verify as _verify
    mode, clauses = _verify._clauses(filled)
    if mode != "all":
        return filled
    return {"all": [*clauses, {"widget": str(wid).split("::", 1)[0], "collection": str(decl["collection"]),
                               "where": dict(where), "acted": str(decl["acted"])}]}


def render(wid: str, action: str, payload: dict | None) -> dict | None:
    """The action's postcondition, rendered over this payload as the card stores it (`card_call`), baselines taken.
    None = nothing declared or nothing renderable."""
    from nucleo.circuit.card_call import card_call
    action, payload = card_call(wid, action, payload)
    tpl = template_of(wid, action)
    if tpl is None:
        return None
    filled = _picked(wid, action, payload, _fill(tpl, dict(payload or {})))
    if not filled:
        return None
    # Demo pass 70, S2/S3: «compare them side by side» and «open the best deal» ran on `results::9642d4-ls1` and the
    # template's clauses — written over the BASE card — read the bare `results` sheet, empty: both read «unmet» over
    # an op that worked, and the circuit would have said so out loud. The op's own instance is what it changed.
    base, _, inst = str(wid or "").partition("::")
    if inst:
        from nucleo.circuit import verify as _verify
        for c in _verify._clauses(filled)[1]:
            for key in ("widget", "canvas"):
                if str(c.get(key) or "").strip().lower() == base.strip().lower():
                    c[key] = str(wid)
    try:
        _baseline.snapshot(filled)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"spec: baseline unreadable for {wid}:{action}: {e}")
    return filled


def target_of(done_when) -> str:
    """The attestable target a spec names: `desktop:wallpaper`, `agenda:meetings`, `youtube:videoId`,
    `canvas:results`. The FIRST clause names it; what the phrase is about is one thing."""
    from nucleo.circuit import verify as _verify
    _mode, clauses = _verify._clauses(done_when)
    for c in clauses:
        if c.get("desktop"):
            return f"desktop:{c['desktop']}"
        if c.get("canvas"):
            return f"canvas:{str(c['canvas']).split('::', 1)[0]}"
        wid = str(c.get("widget") or "").split("::", 1)[0].strip().lower()
        if wid and c.get("field"):   # a reported field names what is true, like a stored one (V2-884)
            return f"{wid}:{str(c['field']).removeprefix('report.')}"
        if wid:
            coll = str(c.get("collection") or "").strip()
            return f"{wid}:{coll}" if coll else wid
    return ""


def catalogue() -> dict[str, str]:
    """Every declared template in the catalogue, `target → widget:action` — what the escalate schema lists."""
    out: dict[str, str] = {}
    try:
        from widgets import runtime as _rt
        for w in _rt.catalog():
            base = str(w.get("id") or "").strip().lower()
            for name, spec in ((_manifest(base).get("actions") or {}) if base else {}).items():
                if isinstance(spec, dict) and isinstance(spec.get(TEMPLATE_KEY), (dict, list)):
                    t = target_of(spec[TEMPLATE_KEY])
                    if t:
                        out.setdefault(t, f"{base}:{name}")
    except Exception:  # noqa: BLE001
        pass
    return out


# ── the brief question and the completion gate ────────────────────────────────────────────────────────────

END_INSTRUCTIONS = (
    "When this order is DONE, which of these end states will be true? They are what the widgets can attest "
    "(a wallpaper set, a meeting in the calendar, a video playing, a message sent, a section of the document "
    "in view). Answer 'none' when the order leaves none of them true — a question, a remark, a close, a scroll.")


NO_END_STATE = "none"


# ── the ledger ────────────────────────────────────────────────────────────────────────────────────────────

SETTLED_S = 300.0                  # a met/unverifiable spec stays readable for five minutes (the pulse, the prompt)


def _is_started(e: dict) -> bool:
    from nucleo.circuit import verdict as _verdict
    return _verdict.of(e.get("status")) is _verdict.STARTED     # what older rows stored as «open» included


def _sweep(now: float) -> None:
    def keep(e: dict) -> bool:
        age = now - float(e.get("born") or 0)
        return age < TTL_S if _is_started(e) else (now - float(e.get("met_at") or e.get("born") or 0)) < SETTLED_S
    _OPEN[:] = [e for e in _OPEN if keep(e)]
    del _OPEN[:-_MAX]


def _emit(label: str, e: dict, **extra) -> None:
    try:
        from nucleo.circuit import verify as _verify
        from voice.observer import emit
        ex = {"id": e.get("id"), "target": e.get("target"), "source": e.get("source"),
              "task_id": e.get("task_id"), "status": e.get("status"), "cat": "spec", **extra}
        if e.get("trace"):
            ex["trace"] = e["trace"]
        emit("spec", label, text=_verify.describe(e.get("done_when")) or str(e.get("text") or "")[:120],
             role="system", extra=ex)
    except Exception:  # noqa: BLE001
        pass


def _turn() -> str:
    """The turn a spec is born in — the identity `reply_receipts` reads to tell THIS turn's end states from others'."""
    try:
        from voice import trace
        return trace.current()
    except Exception as e:  # noqa: BLE001 — no trace: the spec belongs to no turn
        return str(logger.debug(f"spec: no turn to stamp — {e!r}") or "")


def open(done_when, *, text: str = "", source: str = "", widget: str = "", action: str = "",
         task_id: str = "", trace: str = "", now: float | None = None, replaceable: bool = True) -> dict | None:  # noqa: A001
    """Remember one end state that is now owed. None when there is nothing readable to remember. `replaceable=False`:
    its writer holds it (the real call's end, a playbook's own): no inferred end nor the worker's goal replaces it."""
    from nucleo.circuit import verify as _verify
    if not _verify._clauses(done_when)[1]:
        return None
    now = time.time() if now is None else now
    _sweep(now)
    e = {"id": f"s{int(now * 1000) % 10_000_000}", "done_when": copy.deepcopy(done_when),
         "target": target_of(done_when), "text": str(text or "")[:300], "source": str(source or ""),
         "widget": str(widget or ""), "action": str(action or ""), "task_id": str(task_id or ""),
         "trace": str(trace or _turn()), "born": now, "status": "started", "last": None, "checks": 0, "tries": 0,
         "replaceable": bool(replaceable)}
    _OPEN.append(e)
    del _OPEN[:-_MAX]
    if e["task_id"]:
        persist(e["task_id"], e)
        from nucleo.circuit import progress   # what the task will be judged by, on its row's timeline
        progress.harness_set(e["task_id"], e)
    _emit("🎯 spec: nace con la petición", e)
    return e


def open_specs(now: float | None = None) -> list[dict]:
    """The end states still OWED (status open). `settled()` has the ones that just closed."""
    _sweep(time.time() if now is None else now)
    return [e for e in _OPEN if _is_started(e)]


def settled(now: float | None = None) -> list[dict]:
    _sweep(time.time() if now is None else now)
    return [e for e in _OPEN if not _is_started(e)]


def reset() -> None:
    _OPEN.clear()


def by_id(sid: str) -> dict | None:
    """The end state with this id, still in the ledger (open, or settled a moment ago); None once swept."""
    return next((e for e in reversed(_OPEN) if sid and e.get("id") == sid), None)


def asserting(row: str, verdict: str, *, tell: bool = False) -> dict | None:
    """What a line about the act of request row `row` asserts — its end state (the latest the row opened) and the
    `verdict` the line says, and the row (its end state is saved there: `of_task`, what a re-read past the sweep or a
    restart can fall back to) — for the out-of-turn mouth to re-read right before it is said (`notices.notify`).
    None when no end state of that row is kept: the line is said as it is."""
    e = next((x for x in reversed(_OPEN) if row and str(x.get("row") or "") == str(row)), None)
    return {"spec": e["id"], "row": str(row), "is": verdict, **({"tell": True} if tell else {})} if e else None


def withdraw(e: dict, row: str = "") -> None:
    """An entry whose act did not run (its door refused or ASKED, V2-851): nothing is owed — said once, so the
    timeline never shows it open forever, and its copy on the row (`persist`) goes too, so a restart never judges
    it again (`ledger.settle_unclaimed`). Only the copy this entry wrote: a newer end state of the row stays."""
    if any(x is e for x in _OPEN):
        _emit("↩️ spec: retirada — el acto no corrió", e)
    _OPEN[:] = [x for x in _OPEN if x is not e]
    for uid in {str(u) for u in (row, e.get("row"), e.get("task_id")) if u}:
        if (of_task(uid) or {}).get("born") == e.get("born"):
            from nucleo.circuit import ledger as _tasks
            _tasks.store().artifact_put(uid, ARTIFACT_SLOT, {})


def attest(e: dict | None, *, now: float | None = None) -> bool | None:
    """Read the spec against the product now: True met (closed), False unmet (stays open), None unreadable."""
    if not e:
        return None
    from nucleo.circuit import reported as _reported, verify as _verify
    e["checks"] = int(e.get("checks") or 0) + 1
    try:
        out = True if e.get("existing") else None if e.get("met_at_birth") else _verify.check(e.get("done_when"), now)
    except Exception:  # noqa: BLE001
        out = None
    heard = out is not False or not _reported.unheard(e, now)   # a report older than the act is no verdict on it
    e["last"] = out = out if heard else None
    if out is True:
        if e.get("last_seen") != "met":     # what it READ, said once: a re-read that changes nothing says nothing (H4)
            _emit("✅ spec: cumplida", e)   # whoever acts on it settles (`circuit.settle`)
    elif out is False:
        # said when what is missing CHANGES, never at every read (V2-852 T10: 325 identical events in one flow)
        missing = "; ".join(_verify.missing(e.get("done_when"), now))[:300]
        if e.get("last_seen") != "unmet" or e.get("last_missing") != missing:
            _emit("❌ spec: sin cumplir todavía", e, missing=missing, checks=e["checks"])
        e["last_missing"] = missing
    elif not _reported.mark(e, out, "" if heard else _reported.PENDING) and e.get("last_seen") != "unreadable":   # V2-884 A6: a wait is not unreadable
        _emit("🫥 spec: no verificable — la app no lo declara", e)
    e["last_seen"] = {True: "met", False: "unmet"}.get(out) or e.get("awaiting") or "unreadable"
    if e.get("task_id"):
        persist(e["task_id"], e)
    return out


def landed(wid: str, action: str, res, *, entry: dict | None = None) -> None:
    """A write the card absorbed into a row it ALREADY held answers `existing` (T-19 R10): the end state that write
    owed is met by that row — the same outcome the list's done count reads, so the two never contradict. A start
    the card answered as already happening (`noop`) changes what it owes, never settles it: no `changed` can come,
    so it owes that the field is PRESENT now, read from what the surface reports (the stored state is no proof)."""
    ok = isinstance(res, dict) and res.get("ok") is not False
    e = entry or next((x for x in reversed(_OPEN) if x.get("widget") == wid and x.get("action") == action
                       and _is_started(x)), None)
    if e is not None and ok and res.get("noop"):
        e["done_when"] = _now_present(e.get("done_when"))
    row = res.get("existing") if ok else None
    if e is not None and isinstance(row, dict) and row:
        e["existing"] = row


def _now_present(dw):
    """The same end state with every `changed` read as `present`: what a start that did nothing still owes."""
    if isinstance(dw, list):
        return [_now_present(c) for c in dw]
    if not isinstance(dw, dict):
        return dw
    out = {k: _now_present(v) if k in ("all", "any") else v for k, v in dw.items()}
    if str(out.get("expect") or "").lower() == "changed":
        out["expect"] = "present"
        out.pop("baseline", None)
    return out


def open_for_action(wid: str, action: str, payload: dict | None, *, text: str = "", source: str = "flash",
                    trace: str = "") -> dict | None:
    """The one call the data-op door makes BEFORE the op runs (the baseline of a `changed` clause is what the
    value was before): the action's rendered postcondition becomes an open spec, or nothing when the widget
    declares none."""
    try:
        dw = render(wid, action, payload)
        if not dw:
            return None
        e = open(dw, text=text, source=source, widget=wid, action=action, trace=trace)
        if e is not None:
            e["payload"] = copy.deepcopy(payload or {})   # what the app's declared next steps are rendered from
        return e
    except Exception as e:  # noqa: BLE001
        logger.debug(f"spec: no spec for {wid}:{action}: {e}")
        return None


# ── durability ────────────────────────────────────────────────────────────────────────────────────────────

def persist(task_id: str, e: dict) -> None:
    try:
        from nucleo.circuit import ledger as _tasks
        _ts = _tasks.store()   # nucleo/tasks is memory.tasks_store's one importer
        if e.get("source") == "send" and not e.get("goal"):   # an act's end state over the errand's own: the errand's
            b = _ts.artifact_get(task_id, ARTIFACT_SLOT) or {}  # kept beside it (`goal`), which its end reads (V2-965)
            e["goal"] = b.get("goal") or (b.get("done_when") if b.get("source") not in ("send", None) else None)
        _ts.artifact_put(task_id, ARTIFACT_SLOT, {
            "done_when": e.get("done_when"), "target": e.get("target"), "source": e.get("source"),
            "text": e.get("text"), "born": e.get("born"), "status": e.get("status"), "last": e.get("last"),
            "checks": e.get("checks"), "tries": e.get("tries"), "unverifiable": bool(e.get("unverifiable")),
            "met_at_birth": bool(e.get("met_at_birth")), "widget": e.get("widget"), "action": e.get("action"),
            "act": e.get("act"), "call": e.get("call"), "ref": e.get("ref"), "replaceable": e.get("replaceable", True),
            **({"goal": e["goal"]} if e.get("goal") else {})})
    except Exception:  # noqa: BLE001
        pass


def of_task(task_id: str) -> dict | None:
    try:
        from nucleo.circuit import ledger as _tasks
        _ts = _tasks.store()   # nucleo/tasks is memory.tasks_store's one importer
        got = _ts.artifact_get(task_id, ARTIFACT_SLOT)
        return got if isinstance(got, dict) else None
    except Exception:  # noqa: BLE001
        return None


# ── the errand: born with it, asked for once, told to the worker ──────────────────────────────────────────

def born(rec, ctx: dict | None = None) -> None:
    """Called where every commission is recorded (`nucleo/tasks.opened`). With a `done_when` on the record it
    opens the spec and persists it; without one it asks for it ONCE, off the hot path, and tells the worker.
    Never raises, never waits."""
    try:
        dw = dict(getattr(rec, "done_when", None) or {})
        uid = str(getattr(rec, "uid", "") or "")
        from nucleo.workers.prompts import playbook as _playbook
        own = _playbook.declared_end(getattr(rec, "kind", ""), ctx)   # a playbook that declares its end: it wins over
        dw = own or dw                                                   # the model's own (a build's receipt never dropped)
        if _cont.takes_over(rec, ctx):
            return                          # a continuation's end state is its ROW's (V2-835 T4)
        if dw and not (ctx or {}).get("relay_gen"):
            # Demo pass 62: the model's own `done_when` goes through what an inferred one does (a baseline, sanitised);
            # nothing readable left → inferred, as if it had come without one.
            dw = _sanitize(_without_the_assistants_name(dw) or {}) or {}
            if dw:
                dw = bind_sheet(dw, (ctx or {}).get("sheet") or getattr(rec, "sheet", ""))
                _baseline.snapshot(dw)
                try:
                    rec.done_when = dw
                except Exception:  # noqa: BLE001
                    pass
        if dw:
            e = open(dw, text=str(getattr(rec, "goal", "") or ""), source=PLAYBOOK if own else str((ctx or {}).get("src") or "worker"),
                     task_id=uid, trace=str(getattr(rec, "trace_id", "") or ""), replaceable=not own)
            _cont.mark_met_at_birth(e, rec, ctx)
            if e:
                _schedule(_tell_worker(rec, e))
            return
        if (ctx or {}).get("relay_gen"):
            return                          # a relay continues an errand whose spec is already on the row
        if str((ctx or {}).get(END_KEY) or "") == NO_END_STATE:
            return                          # the turn's END verdict surely said «none»: never re-inferred (T-19 R6)
        _schedule(_ask_once(rec, ctx or {}))
    except Exception as e:  # noqa: BLE001
        logger.debug(f"spec: born skipped: {e}")


_BG: set = set()


def _ended(rec) -> bool:
    """The record's worker is over — what `_tell_worker` already stopped on."""
    return str(getattr(rec, "status", "") or "") in ("done", "error", "cancelled", "relevada")


def _schedule(coro) -> None:
    import asyncio
    try:
        t = asyncio.ensure_future(coro)
        _BG.add(t)
        t.add_done_callback(_BG.discard)
    except RuntimeError:
        coro.close()


async def _ask_once(rec, ctx: dict) -> None:
    """The errand came without its end state: one model call the size of the errand namer writes it in the
    grammar, or says there is none readable — and then the errand is UNVERIFIABLE, which is a state the
    operator hears at the end, never «It is done»."""
    dw = await infer(str(getattr(rec, "goal", "") or ""))
    dw = None if presence_only(dw) else dw      # a card's state is never the request's end state (V2-852 T10)
    uid = str(getattr(rec, "uid", "") or "")
    if held_by_its_act(uid):
        return                              # its act already ran: the real call's end state is the row's (CRIT-T2e)
    if dw and _ended(rec):
        return                              # judged without it: opened now, nobody would close it (T-19 R6)
    if not dw:
        e = {"id": f"u{int(time.time() * 1000) % 10_000_000}", "done_when": {}, "target": "",
             "text": str(getattr(rec, "goal", "") or "")[:300], "source": str(ctx.get("src") or "worker"),
             "task_id": uid, "born": time.time(), "status": "unverifiable", "unverifiable": True,
             "last": None, "checks": 0, "tries": 0}
        try:
            rec.spec_unverifiable = True
        except Exception:  # noqa: BLE001
            pass
        if uid:
            persist(uid, e)
        _emit("🫥 spec: el encargo no acaba en nada que un widget pueda atestiguar", e)
        return
    dw = bind_sheet(dw, ctx.get("sheet") or getattr(rec, "sheet", ""))
    try:
        rec.done_when = dict(dw)
    except Exception:  # noqa: BLE001
        pass
    e = open(dw, text=str(getattr(rec, "goal", "") or ""), source=f"{ctx.get('src') or 'worker'}+inferred",
             task_id=uid, trace=str(getattr(rec, "trace_id", "") or ""))
    _cont.mark_met_at_birth(e, rec, ctx)
    if e:
        await _tell_worker(rec, e)


def worker_line(done_when) -> str:
    from nucleo.circuit import verify as _verify
    said = _verify.describe(done_when)
    if not said:
        return ""
    return ("OBJETIVO MEDIBLE (nació con el encargo; el motor lo comprueba contra la verdad del producto al "
            f"acabar y te relanza con lo que falte): {said}. Si al entender el encargo ves que la condición es "
            "otra, afínala con 'python -m nucleo.cli.report goal @objetivo.json'; nunca la retires.")


async def _tell_worker(rec, e: dict, *, wait_s: float = 90.0) -> None:
    """The worker hears what «done» means as its first injected turn. Waits for the session to exist; a
    record still queued in the pool gets it by piggyback, as any injection does."""
    import asyncio
    line = worker_line(e.get("done_when"))
    if not line:
        return
    t0 = time.time()
    while getattr(rec, "session", None) is None and time.time() - t0 < wait_s:
        if _ended(rec):
            return
        await asyncio.sleep(0.5)
    try:
        if getattr(rec, "session", None) is not None:
            await rec.session.inject(line)
        else:
            from nucleo.workers.session import Inject
            rec.injects.append(Inject(text=line, ts=time.time()))
    except Exception as ex:  # noqa: BLE001
        logger.debug(f"spec: could not tell the worker its goal: {ex}")


_INFER_TIMEOUT_S = 12.0


def _readable() -> dict[str, dict]:
    """What each card DECLARES a spec can read — its collections (manifest) and whether it declares `empty`
    (its view). Live pass 62, A1: the model wrote `results.view[title~=27]` for a monitor hunt — a collection no
    card declares — and the spec was born unverifiable. It can only name what is here."""
    out: dict[str, dict] = {}
    try:
        from widgets import rows as _rows, runtime as _rt
        from nucleo import truth as _truth
        for w in _rt.catalog():
            base = str(w.get("id") or "").strip().lower()
            if not base:
                continue
            cols = sorted(_rows.declared(base))
            view = _truth.widget_view(base) or {}
            has_empty = isinstance(view, dict) and "empty" in view
            if cols or has_empty:
                out[base] = {"collections": cols, "empty": has_empty,
                             "fields": {c: fs for c in cols if (fs := create_fields(base, c))}}
    except Exception:  # noqa: BLE001
        pass
    return out


def create_fields(wid: str, collection: str) -> list[str]:
    """The payload keys of the collection's create action (`via.put`): the fields a clause's `with` names (T-19 R2)."""
    from widgets import rows as _rows, runtime as _rt
    put = str(((_rows.spec(wid, collection).get("via") or {}).get("put")) or "")
    payload = (((_rt.get(wid) or {}).get("actions") or {}).get(put) or {}).get("payload") if put else None
    return [str(k) for k in payload][:14] if isinstance(payload, dict) else []


def _sanitize(done_when: dict) -> dict | None:
    """Keep only the clauses the product can read (a DECLARED collection, a field the card's view carries). An
    unreadable clause is DROPPED, never rewritten into «the card is not empty» (V2-852 T10): a card's state is evidence
    for `verify`, never the request's end state. Nothing left → None: the worker states it at checkpoint 1."""
    from nucleo.circuit import verify as _verify
    from widgets import acceptance as _acceptance, rows as _rows
    mode, clauses = _verify._clauses(done_when)
    kept: list[dict] = []
    for c in clauses:
        kind = _verify.kind_of(c)
        wid = str(c.get("widget") or "").strip().lower().split("::", 1)[0]
        if kind == "field" and wid:
            try:              # demo pass 78: `documento.content`, the view carries `body` — unreadable, dropped
                from nucleo import truth as _truth
                fview = _truth.widget_view(wid)
            except Exception:  # noqa: BLE001
                fview = None
            head = str(c.get("field") or "").split(".", 1)[0].strip()
            if isinstance(fview, dict) and fview and head and head not in fview:
                continue
        if kind != "rows":
            kept.append(c)
            continue
        coll = str(c.get("collection") or "").strip()
        if coll and (coll in _rows.declared(wid) or coll == _acceptance.COLLECTION):   # its criteria: any widget's, built or not
            kept.append(c)
    held = {RECEIPT: done_when[RECEIPT]} if isinstance(done_when, dict) and done_when.get(RECEIPT) else {}
    return {mode or "all": kept, **held} if kept and not presence_only(kept) else None


def presence_only(done_when) -> bool:
    """Every clause only says a card HAS something (not empty, visible, a bare collection): a card's state, never a
    request's end state (V2-852 T10, I2) — «a GLC search» met by its first row. Pure; empty → False."""
    from nucleo.circuit import verify as _verify
    cl = _verify._clauses(done_when)[1]

    def _flag(v) -> bool:
        return isinstance(v, bool) or str(v).strip().lower() in ("true", "false")

    def _field_presence(c) -> bool:
        # a field clause that says only that the field is there or a boolean flag of it (`results.items PRESENT`, C13
        # r5; `empty is false`) — never a value the request named (`status is booked`, `has «Rowan»`)
        return ("field" in c and not ({"has", "count", "where", "with"} & set(c))
                and (("is" not in c and c.get("expect", "present") == "present") or _flag(c.get("is"))))
    return bool(cl) and all(
        c.get("expect") == "visible" or _field_presence(c)
        or (_verify.kind_of(c) == "rows" and not ({"where", "with", "count"} & set(c))
            and c.get("expect", "present") == "present") for c in cl)


from nucleo.circuit import spec_declares as _spec_declares  # noqa: E402 — split by concern (2026-11-06)
from nucleo.circuit.spec_names import _assistant_names, _without_the_assistants_name  # noqa: E402 — split by concern (V2-852)


def _infer_messages(goal: str) -> list[dict]:
    cat = catalogue()
    listing = "\n".join(f"  · {t} ({wa})" for t, wa in list(cat.items())[:40]) or "  (none)"
    readable = _readable()
    cards = "\n".join(
        f"  · {w}: " + ", ".join(([f"collections {', '.join(d['collections'])}"] if d["collections"] else [])
                                + [f"{c} fields {', '.join(fs)}" for c, fs in (d.get("fields") or {}).items()])
        for w, d in list(readable.items())[:30] if d["collections"]) or "  (none)"
    return [
        {"role": "system",
         "content": (
             "You write the END STATE of an errand a personal assistant was given, as a condition its engine can "
             "CHECK against its own widgets when the errand ends. Return ONLY a JSON object in this grammar, or "
             "exactly - when the errand ends in nothing a widget can attest (a report, an answer in words).\n"
             "Grammar: {\"all\": [clause, ...]} — every clause must hold.\n"
             "Clauses:\n"
             "  {\"widget\": W, \"collection\": C, \"where\": {\"title~\": \"text\"}, \"with\": {field: \"value\"}, "
             "\"expect\": \"present\"}  a row exists; `with` = each other value stated for THAT row, by field, verbatim\n"
             "  {\"widget\": W, \"field\": \"path\", \"is\": \"value\"} / \"has\": \"text\" / \"expect\": \"changed\"\n"
             "  {\"desktop\": \"wallpaper\", \"has\": \"text\"} / \"expect\": \"changed\"\n"
             "  {\"canvas\": W, \"expect\": \"visible\"}\n"
             "Prefer \"expect\": \"changed\" when the errand only says WHICH by index or by «that one». Never invent "
             "a target that is not listed. "
             + (f"The assistant is called {', '.join(sorted(_assistant_names()))}: when the errand addresses it by name, "
                "that name is how he spoke to it, never a term to look for. " if _assistant_names() else "")
             + "Targets the widgets attest (target → widget:action):\n" + listing
             + "\nWhat each widget declares a clause may read (only these collections and fields):\n" + cards)},
        {"role": "user", "content": (goal or "").strip()[:1200]},
    ]


async def infer(goal: str, *, timeout: float = _INFER_TIMEOUT_S) -> dict | None:
    """The spec of an errand that came without one — one small model call, the errand namer's shape. None when
    the model says there is none, when it wrote something the grammar cannot read, or when it did not answer."""
    if not (goal or "").strip():
        return None
    try:
        import asyncio

        from nucleo.request import title as _et
        from nucleo.llm.fast_client import FastClient
        spec = _et.spec_for_naming()
        if spec is None:
            return None
        out = await asyncio.wait_for(
            FastClient().complete(_infer_messages(goal), spec=spec, max_tokens=500, no_thinking=True), timeout=timeout)
    except Exception as e:  # noqa: BLE001
        logger.info(f"spec: sin condición inferida ({str(e)[:80]})")
        return None
    return parse(out)


def parse(text) -> dict | None:
    """A model's answer → a `done_when` the grammar reads, or None."""
    raw = str(text or "").strip()
    if not raw or raw == "-":
        return None
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        return None
    try:
        got = json.loads(m.group(0))
    except Exception:  # noqa: BLE001
        return None
    from nucleo.circuit import verify as _verify
    if not isinstance(got, dict) or not _verify._clauses(got)[1]:
        return None
    got = _without_the_assistants_name(got)
    if got is None:
        return None
    got = _sanitize(got)
    if got is None:
        return None
    try:
        _baseline.snapshot(got)
    except Exception:  # noqa: BLE001
        pass
    return got


# ── the worker's own end state (V2-707 F2: a task does not end because the worker SAYS it ended) ──────────

def session_goal(tid, done_when: dict) -> str:
    """HOW SUCCESS IS MEASURED, declared by the worker at the start (`hbnote goal`) — V2-707 F2.

    The model writes the condition (it understood the errand); the ENGINE checks it against the product's truth in
    `_finish` — a task can no longer end because a worker SAID it ended.

    Only ever SET, never cleared by a later report: a worker that re-declares mid-run may refine its
    condition, but a `goal` call with nothing in it must not quietly retire the bar it set for itself."""
    from nucleo import dispatch            # late on purpose: the cycle, and tests rebind `_SESSIONS` — read the LIVE one
    r = dispatch._SESSIONS.get(str(tid))
    if r is None or not isinstance(done_when, dict) or not done_when or held_by_its_act(str(getattr(r, "uid", "") or "")):
        return ""                           # the real call's end state stands (`held_by_its_act`, CRIT-T2e)
    readable = _sanitize(done_when)
    if not readable:
        # THE DOOR TEACHES (V2-852 T10, C13): the worker wrote its goal in prose (`{"goal": "find the best…"}`) and it
        # was dropped in silence, so the row ended with no end state. Unreadable or only a card's presence → refused,
        # with why, so the worker writes it in the grammar against what the cards declare.
        return ("unreadable end state: write what HE asked for in the grammar, on the widget your work fills (prose, an "
                "undeclared collection or only «the widget has something» is not an end state)" + _spec_declares.said(done_when, str(getattr(r, "sheet", "") or "")))
    r.done_when = dict(readable)
    r.last_event_at = time.time()
    _record_on_row(r)
    try:
        from nucleo.circuit import verify as _verify
        from voice.observer import emit
        extra = {"id": str(tid), "done_when": r.done_when}
        if r.trace_id:
            extra.update(trace=r.trace_id, span=f"worker:{tid}")
        emit("task", "🎯 objetivo declarado — así se medirá si está hecho",
             text=_verify.describe(r.done_when), extra=extra)
    except Exception:
        pass
    return ""


#: The key of an end state that also needs a RECEIPT on its row: the artefact slot a door writes when the act is done
#: (an install, …). Met only when that slot was written after the row's end state was born — whatever the task.
RECEIPT = "receipt"


from nucleo.circuit.spec_receipt import by_receipt, his_no, owed, receipt_owed, withdrawn  # noqa: E402,F401 — split by concern (INI-083 N11)


def held_by_its_act(uid: str) -> bool:
    """Does this row's end state declare itself held (`replaceable: false`: the real call's end its exit door wrote,
    a playbook's own)? Then it wins: neither an end inferred at birth nor the worker's declared goal replaces it."""
    return bool(uid) and (of_task(uid) or {}).get("replaceable") is False


def _record_on_row(rec) -> None:
    """The end state the worker stated at checkpoint 1 becomes THE ROW's (V2-852 T10): the entry `close` judges once and
    the `spec` artifact a resume reads, replacing what the commission was born with — its `tries` kept. Never raises."""
    uid = str(getattr(rec, "uid", "") or "")
    try:
        rec.done_when = dw = bind_sheet(dict(rec.done_when), getattr(rec, "sheet", ""))
        _baseline.snapshot(dw)
        owed = [x for x in _OPEN if uid and x.get("task_id") == uid and _is_started(x)]
        tries = max([int(x.get("tries") or 0) for x in owed] + [int((of_task(uid) or {}).get("tries") or 0)])
        for x in owed:
            withdraw(x)
        got = open(dw, text=str(rec.goal or ""), source="worker", task_id=uid, trace=str(rec.trace_id or "")) if uid else None
        if got is not None and tries:
            got["tries"] = tries
            persist(uid, got)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"spec: the worker's end state not recorded on {uid}: {e}")
