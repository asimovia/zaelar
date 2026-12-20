"""Run declared direct widget actions on the engine loop. Confirm through the shared asker.
Other work belongs to start_task. Every receipt describes only what the widget returned.
"""
from __future__ import annotations

import asyncio

from conversation.ports import ToolResult
from nucleo.request import kind as _kind
from nucleo.conversation_host.acts import _asked, _kept, _not_found, _open, _order


def _offered(base: str) -> dict:
    """The actions a widget offers, by its manifest: the internal ones (the card fires them itself) are never offered."""
    from widgets import runtime
    acts = (runtime.get(base) or {}).get("actions")
    return {n: (a if isinstance(a, dict) else {}) for n, a in (acts or {}).items()
            if isinstance(acts, dict) and not (isinstance(a, dict) and (a.get("internal") is True
                                                                        or a.get("row_verb") is True))}


def _widget_target(args: dict) -> "tuple[str, str, dict] | ToolResult":
    """`(card, action, payload)` for a widget action, checked against its manifest — or the result that says why not.
    Work is a task (C16); any other act's id keys go to their rows here."""
    from widgets import read as widget_read
    from widgets import actions as wactions
    from widgets import brief, instances, refs
    named, action = str(args.get("widget") or "").strip(), str(args.get("action") or "").strip()
    payload = args.get("payload") if isinstance(args.get("payload"), dict) else {}
    wid = widget_read.resolve(named)
    if wid is None:
        return _not_found(named)
    base = wid.split("::", 1)[0]
    offered = _offered(base)
    if action not in offered:       # what it cannot do today is a CHANGE of the widget itself, by its id (INI-083 N7)
        return ToolResult("failed", {"reason": "no_such_action", "widget": base, "actions": sorted(offered),
                                     "fields": brief._payload_keys(offered), "change": _kind.change_of(base)})
    card = instances.data_target(wid, _open())
    if not wactions.direct(offered[action], action, offered):  # work: a task with his words, never its fields
        return card, action, {"_work": True}
    if not (got := refs.resolve_ids(base, action, payload, **({"pos": args["pos"]} if args.get("pos") else {}))).ok:   # not a row by identity: the rows, to the CALLER (H5)
        return ToolResult("failed", {"reason": refs.REASON.get(got.needs, "which_one"), "rows": got.rows,
                                     "more": got.more, "key": refs.id_field_for_action(base, action) or "item",
                                     "payload": got.payload or payload, **({"kind": got.kind} if got.kind else {})})
    return card, action, got.payload


async def _on_engine_loop(coro):
    """A widget's act runs on the engine's loop, where its cards and their processes live (`dispatch._LOOP`); with
    none (a test, a bare host), here."""
    from nucleo import dispatch
    loop = dispatch._LOOP
    if loop is None or not loop.is_running():
        return await coro
    return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(coro, loop))


def _ask(card: str, action: str, payload: dict) -> ToolResult:
    """An act its widget asks his yes for: the confirm gate's verdict, then its question on its row (`acts._asked`)."""
    from widgets import confirm_gate
    d = confirm_gate.decide(card, action, payload) or {}
    if d.get("kind") == "empty":                   # nothing would go: it already is so — no question, no row (P5)
        return ToolResult("ok", {"widget": card, "action": action, "outcome": "already", "done": "met"})
    if d.get("kind") == "which":                   # what it acts on cannot be named: «which?», no row (P5b, D-b)
        return ToolResult("failed", {"reason": "which_one", "asks": d["asks"], "candidates": d["candidates"]})
    if d.get("kind") != "ask":
        return ToolResult("failed", {"reason": d.get("kind") or "not_asked", "said": d.get("sentence", "")})
    return _asked(card, action, payload, d["question"], more={"widget": card, "action": action},
                  **({"retained": {"n": d["n"]}} if d.get("n") is not None else {}))   # the count the yes re-reads


def _is_task(card: str, action: str) -> ToolResult:
    """Only start_task can open work. Return the action name without executing it here."""
    return ToolResult("failed", {"reason": "this_is_a_task", "started": False, "call": "start_task",
                                 "widget": card, "action": action})


def _mount(card: str, action: str, src: str) -> int | None:
    """An act whose output lives in its card (its manifest declares the mount, or that it produces) brings the card —
    and so does one whose end state is read on the screen (`report.*`) when its card is not on it: only the card can say
    it. The show's `seq`, when the act's verdict must wait for it, else None."""
    from nucleo.circuit import spec
    from widgets import effects, producers
    base = card.split("::", 1)[0]
    if spec.reads_screen(spec.template_of(base, action)) and not on_screen(card):
        return _order("show", card, src, action=action)   # the act's clock starts when the screen confirms the show
    if effects.carries(base, action, effects.PRESENT_MOUNT) or producers.starts_production(base, action):
        _order("show", card, src, action=action)    # its answer is read with the act's own end state
    return None


async def widget_act(args: dict, effect_id: str | None) -> ToolResult:
    target = await asyncio.to_thread(_widget_target, args if isinstance(args, dict) else {})
    if isinstance(target, ToolResult):
        return target
    card, action, payload, hit = *target, target[2].pop("_ref", None)   # `hit`: the row(s) `pos` named (§22)
    if payload.pop("_work", False) or str((args or {}).get("run_at") or "").strip():   # work, or for LATER: a task,
        return _is_task(card, action)                        # opened by `start_task` alone (C16, V2-953 #6)
    from nucleo.acts import frontend                      # the act policy's one public face (its import order)
    from widgets import actions as wactions
    mode = await asyncio.to_thread(frontend.action_mode_now, card, action, payload)
    if mode == wactions.CONFIRM:
        return _begun(await asyncio.to_thread(_ask, card, action, payload))
    if mode != wactions.FAST:                              # its end lies outside its call: a task (CRIT-T2e)
        return _is_task(card, action)
    from nucleo.acts import data_ops
    box: dict = {}                                         # the end state the door opened for this act
    from nucleo import circuit
    was = await asyncio.to_thread(circuit.already_so, card, action, payload)   # read before the act changes it
    res = await _on_engine_loop(data_ops.dispatch_and_report(card, action, payload, spec_box=box))
    res = res if isinstance(res, dict) else {}
    ok = res.get("ok") is not False and not res.get("error")
    shown = await asyncio.to_thread(_mount, card, action, f"turn:{effect_id or 'widget_action'}") if ok else None
    got = {**receipt(card, res, ok), **({"rows": hit} if hit else {})}
    _kept(effect_id, box.get("entry"))                     # what a line about this act re-reads before it is said
    if done := await asyncio.to_thread(_done, card, action, box.get("entry"), ok, shown):   # read back where it lives
        got = {("card_done" if k == "done" else k): v for k, v in got.items()}   # a card's own `done` (a count) stays its
    from nucleo.conversation_host.tools_read import _text_evidence   # what it answered backs a figure, as a read does
    from conversation.ports import SOUND
    from widgets import producers
    heard = ok and done.get("done") != "unmet" and producers.starts_production(card.split("::", 1)[0], action)
    return ToolResult("ok" if ok else "rejected", {"widget": card, "action": action, **got, **done,
                                                   **({"says": SOUND} if heard else {}),   # he hears it: nothing to say
                                                   **({"already": True} if ok and was else {}),   # it was so before
                                                   "on_screen": await asyncio.to_thread(on_screen, card)},
                      _text_evidence(f"widget:{card}", _values(got)) if ok else ())


def _done(card: str, action: str, entry, ok: bool, shown: int | None = None) -> dict:
    """Require screen acceptance if mounted. A read answers at the door, a write by its end state."""
    from nucleo import circuit
    from nucleo.circuit import spec
    if spec.door_only(spec.template_of(card.split("::", 1)[0], action)) and circuit.receipt_waits():
        return {"done": "met" if ok else "unmet"}
    if shown and circuit.receipt_waits() and circuit.order_done(shown).get("done") == "unmet":
        return {"done": "unmet", "why": "not_shown"}            # its card was refused the screen: nothing will report
    return circuit.receipt_done(entry, ok)


def _begun(got: ToolResult) -> ToolResult:
    """An act that asks first or opens a task has begun, nothing more: `done: started` (a door that refused it, `unmet`)
    — with the switch off, the receipt as it was."""
    from dataclasses import replace

    from nucleo import circuit
    if not circuit.receipt_waits() or not isinstance(got.data, dict):
        return got
    return replace(got, data={**got.data, "done": "started" if got.status == "ok" else "unmet"})


def on_screen(card: str) -> bool:
    """Closing playback may leave the widget open. Report the actual canvas state."""
    base = card.split("::", 1)[0]
    return any(i.split("::", 1)[0] == base for i in _open())


#: how much of a card's answer goes back to the model (a list cut to its first items, a text to its first characters)
RECEIPT_ITEMS, RECEIPT_CHARS = 8, 400
#: the whole receipt, serialized: each level is bounded, and so is the sum (a card's answer, every step of the run)
RECEIPT_MAX = 1200
#: what the model reads first of a card's answer — what it said and did — is declared (`declared.json` `receipt_answer`)
CUT = "…"
_NO_ROOM = object()  # None is a valid result, even before other fields
_PLAIN = (str, int, float, bool, type(None))   # a value a receipt carries as it is (a row's fields at its last level)


def _values(v):
    """Field labels and omitted-item counts describe the envelope, never the result."""
    if isinstance(v, dict):
        return [_values(x) for k, x in v.items() if k != CUT]
    return [_values(x) for x in v] if isinstance(v, list) else v


def _bounded(v, depth: int = 0, items: int = RECEIPT_ITEMS, chars: int = RECEIPT_CHARS, deep: int = 3):
    """`v` bounded level by level; at the last level a row keeps its plain fields as fields, the rest counted (C2)."""
    from nucleo.conversation_host.figures import preview
    if isinstance(v, _PLAIN):
        return preview(v, chars, CUT) if isinstance(v, str) else v
    seq = list(v.items()) if isinstance(v, dict) else list(v) if isinstance(v, (list, tuple)) else None
    if seq is None:
        return preview(str(v), chars, CUT)
    kept = [x for x in seq if depth < deep or isinstance(x[1] if isinstance(v, dict) else x, _PLAIN)][:items]
    if isinstance(v, dict):
        out = {str(k): _bounded(x, depth + 1, items, chars, deep) for k, x in kept}
        return out | ({CUT: len(v) - len(out)} if len(v) > len(out) else {})
    return [_bounded(x, depth + 1, items, chars, deep) for x in kept] + ([CUT] if len(v) > len(kept) else [])


# Reduce the visible rows and text together. Never turn a structured result into partial JSON.
SHRUNK_ITEMS, SHRUNK_CHARS, SHRUNK_DEEP = 3, 60, 4


def _size(d: dict) -> int:
    import json
    return len(json.dumps(d, ensure_ascii=False, default=str))


def _fit(out: dict, k: str, raw):
    for shape in ((), (SHRUNK_ITEMS, SHRUNK_CHARS, SHRUNK_DEEP), (2, 30, SHRUNK_DEEP), (1, 15, SHRUNK_DEEP)):
        v = _bounded(raw, 1, *shape)
        if _size(out | {k: v, CUT: 999}) <= RECEIPT_MAX:
            return v
    return _NO_ROOM


def receipt(card: str, res: dict, ok: bool) -> dict:
    """Fit declared answer fields first. Refusal reasons and open questions must survive intact."""
    fields = {k: v for k, v in res.items() if k not in ("ok", "say", "say_args")}
    out: dict = {}
    first = [str(k) for k in __import__("nucleo.conversation_host.declared", fromlist=["x"]).declared().get(
        "receipt_answer") or ()]
    order = [k for k in first if k in fields] + [k for k in fields if k not in first]
    for i, k in enumerate(order):
        # Leave room for the refusal marker. Its full explanation travels separately.
        if (v := _fit(out if ok else out | {"says": "door"}, k, fields[k])) is _NO_ROOM:
            out[CUT] = len(order) - i                  # no room left for this field or any after it
            break
        out[k] = v
    if not ok:
        line = __import__("nucleo.request.refusal_line", fromlist=["x"]).speakable(card, res)   # its `error` is for the model
        out |= {"why": line, "says": "door"} if line else {"why": str(res.get("why") or res.get("error") or res.get(
            "message") or "refused")}                  # a door's declared reason (`why`) first
        if res.get("asks"):
            out["asks"] = res["asks"]          # a question to him holds the answer's acts: never cut with the fields
    return out


def ran(key: str, asked: dict, verdict: str = "") -> dict:
    """What his answer to a one-step question of ours did, from the answer door's own record (P4): the decision it took
    (`decision`; `verdict`, the host's proof, P6) — none, and the question is handed back, never «not done»; his no —
    nothing was done (`cancelled`); the same row asking again (P5) — its new question, said by its gate; his yes — the
    act's receipt and the `done` the ACT attests (its receipt's, else its row's verdict), `started` while it still runs
    or was handed on, else `unverifiable`: never `met` deduced from `ok` (CRIT-CT18)."""
    from nucleo.circuit import asker, ledger, waits
    art = asker.artefact(key)
    if art.get("ask_id") and str(art["ask_id"]) != str(asked.get("ask_id") or "") and art.get("state") == "pending":
        return {"asked": str(art.get("question") or ""), "ask_id": str(art["ask_id"]), "says": "door",
                "answers": list(art.get("options") or [])}      # its count changed: the same row asks again (P5)
    decided, changed = verdict or str(art.get("decision") or ""), __import__("nucleo.dispatch.confirm", fromlist=["x"]).CHANGED
    if decided not in ("yes", "no") and decided != changed:
        return {"asked": str(asked.get("question") or ""), "ask_id": str(asked.get("ask_id") or ""), "says": "door",
                "answers": list(asked.get("options") or [])}
    if decided == "no" or decided == changed:    # his no, or his words as a parked start's new order (started)
        return {"answered": decided, "done": "cancelled" if decided == "no" else "started"}
    res = art.get("result")
    if res is None and art.get("state") == waits.APPROVED and waits.said_under_way(str(asked.get("ask_id") or ""),
                                                                                   _owed(key, asked)):
        return {"answered": "yes", "done": "started"}
    res = asker.artefact(key).get("result") if res is None else res      # it ended meanwhile: what it left
    if isinstance(res, dict) and res.get("outcome") == "already":
        return {"answered": "yes", "outcome": "already", "done": "met"}
    started = (asked.get("retained") or {}).get("kind") == "start" and isinstance(res, dict) and res.get("ok")
    if started or (isinstance(res, dict) and (res.get("worker") or res.get("relayed_to"))):
        return {"answered": "yes", "done": "started", **({"errand": True} if started else {})}   # handed on: it runs there
    inner = res.get("result") if isinstance(res, dict) and isinstance(res.get("result"), dict) else res
    inner = inner if isinstance(inner, dict) else {}
    ok = inner.get("ok", True) is not False and not inner.get("error")
    card = str((asked.get("retained") or {}).get("widget") or "")
    row = ledger.store().task_get(key) or {}
    done = str(inner.get("done") or row.get("verdict") or "unverifiable")
    return {"answered": "yes", "ran": receipt(card, inner, ok), "done": done}


def _owed(key: str, asked: dict):
    """The receipt owed for an act said «under way»: left ONCE, when it ends, in the owed ledger (`notices`, keyed by
    its question: one attempt), in the language of his answer."""
    from nucleo.conversation_host import routing
    near = routing.said()

    async def owed() -> None:
        from nucleo.pulse import notices
        line = ran_line(ran(key, asked, "yes"), asked, near)
        await notices.notify("zaelar", line, key=f"answer_ran:{asked.get('ask_id') or key}", task_id="", kind="info")
    return owed


def ran_line(ran: dict, asked: dict, near: str, rest: str = "not_done") -> str:
    """The receipt of his answer, worded as any act that landed (`Words.acted`): what the host says when it took his
    exact answer itself (P6), as `task_say`'s reply says it."""
    from nucleo.conversation_host.words import PackWords
    ret = asked.get("retained") or {}
    if ran.get("asked") or ran.get("done") == "cancelled":   # no act to tell: the question, said again — or his no, in
        return str(ran.get("asked") or "") or PackWords().line("said_no", near)   # its own line (never a lost answer)
    act = {"act": "widget_action", "args": {"widget": ret.get("widget"), "action": ret.get("action")},
           "data": {**(ran.get("ran") or {}), "done": ran.get("done"), "outcome": ran.get("outcome")}}
    return PackWords().acted([act], near, rest)
