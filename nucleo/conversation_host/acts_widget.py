"""Direct actions run on the engine loop. Confirm through the shared asker and hand work to start_task."""
from __future__ import annotations

import asyncio
from dataclasses import replace

from nucleo import circuit

from conversation.ports import ACT_CLASS, ACT_HANDLE, REFUSED, SOUND, ToolResult
from nucleo.request import asked, kind as _kind
from nucleo.conversation_host import routing
from nucleo.conversation_host.declared import declared
from nucleo.conversation_host.acts import _asked, _kept, _not_found, _open, _order, act_class


def _offered(base: str) -> dict:
    """The actions a widget offers, by its manifest: the internal ones (the card fires them itself) are never offered."""
    from widgets import runtime
    acts = (runtime.get(base) or {}).get("actions")
    return {n: (a if isinstance(a, dict) else {}) for n, a in (acts or {}).items()
            if isinstance(acts, dict) and not (isinstance(a, dict) and (a.get("internal") is True
                                                                        or a.get("row_verb") is True))}


def _widget_target(args: dict) -> "tuple[str, str, dict] | ToolResult":
    """Resolve the declared action and row identities before entering the widget."""
    from widgets import actions as wactions, brief, instances, read as widget_read, refs, runtime as runtime_
    named, action = str(args.get("widget") or "").strip(), str(args.get("action") or "").strip()
    payload = args.get("payload") if isinstance(args.get("payload"), dict) else {}
    wid = widget_read.resolve(named)
    if wid is None or runtime_.workers_only(runtime_.get(wid.split("::", 1)[0])):   # only workers drive it
        return _not_found(named)
    base = wid.split("::", 1)[0]
    offered = _offered(base)
    if action not in offered:       # what it cannot do today is a CHANGE of the widget itself, by its id (INI-083 N7)
        return ToolResult("failed", {"reason": "no_such_action", "widget": base, "actions": sorted(offered),
                                     "fields": brief._payload_keys(offered), "change": _kind.change_of(base)})
    card = instances.data_target(wid, _open())
    if not wactions.direct(offered[action], action, offered):  # work: a task with his words, never its fields
        return card, action, {"_work": True}
    pos = args.get("pos")
    if "pos" in payload and "pos" not in (offered[action].get("payload") or {}) and refs.positional(base, action):
        payload = dict(payload)
        nested = payload.pop("pos")
        if not nested or (pos is not None and pos != nested):
            return ToolResult("failed", {"reason": "which_one"})
        pos = nested
    if not (got := refs.resolve_ids(card, action, payload, **({"pos": pos} if pos is not None else {}))).ok:
        return ToolResult("failed", {"reason": refs.REASON.get(got.needs, "which_one"), "rows": got.rows,
                                     "more": got.more, "key": refs.id_field_for_action(base, action) or "item",
                                     "payload": got.payload or payload, **({"kind": got.kind} if got.kind else {})})
    return card, action, got.payload


async def _on_engine_loop(coro):
    """Run on the widgets’ engine loop, or here in a bare host."""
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
    """Mount visible output. Wait for the show receipt only for a screen-dependent end state."""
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
    from nucleo.acts import frontend, data_ops
    from widgets import actions as wactions, producers, state_render
    work = payload.pop("_work", False) or str(args.get("run_at") or "").strip()
    mode = wactions.ESCALATE if work else await asyncio.to_thread(frontend.action_mode_now, card, action, payload)
    if mode == wactions.CONFIRM:
        return _begun(await asyncio.to_thread(_ask, card, action, payload))
    if mode != wactions.FAST:                              # its end lies outside its call: a task (CRIT-T2e)
        return _is_task(card, action)
    kind = act_class("widget_action", args)
    if not kind:
        return ToolResult("failed", {"reason": "unclassified_action", "action": action})
    if (ends := await asyncio.to_thread(state_render.ends, card, action)) or kind in asked.CHANGES:   # undoes his work: his words
        scope = await asyncio.to_thread(asked.read, routing.said(), asked.STOP if ends else kind, suggestion=routing.take_suggestion() if ends else routing.ours(),
                                        target=f"{card}: {ends}" if ends else f"{card.split('::')[0]}.{action}")
        if scope != asked.REQUESTED:
            return ToolResult("failed", {"reason": scope, "action": action})
    box: dict = {}                                         # the end state the door opened for this act
    was = await asyncio.to_thread(circuit.already_so, card, action, payload)   # read before the act changes it
    res = await _on_engine_loop(data_ops.dispatch_and_report(card, action, payload, spec_box=box))
    res = res if isinstance(res, dict) else {}
    ok = res.get("ok") is not False and not res.get("error")
    shown = await asyncio.to_thread(_mount, card, action, f"turn:{effect_id or 'widget_action'}") if ok else None
    _kept(effect_id, box.get("entry"))
    done = await asyncio.to_thread(_done, card, action, box.get("entry"), ok, shown)
    host = {"widget": card, "action": action, **done, "on_screen": await asyncio.to_thread(on_screen, card)}
    if ok and host["on_screen"]:
        host.update(declared()["visible_window"])
    rows = {"rows": hit} if hit else {}
    got = receipt(card, res, ok, reserved=_HOST | host.keys() | rows.keys()) | rows
    from nucleo.conversation_host.tools_read import _text_evidence   # what it answered backs a figure, as a read does
    heard = ok and done.get("done") != "unmet" and producers.starts_production(card.split("::", 1)[0], action)
    return ToolResult("ok" if ok else "rejected", {**host, **got,
                                                   **({"says": SOUND} if heard else {}),   # he hears it: nothing to say
                                                   **({"already": True} if ok and was else {})},   # it was so before
                      _text_evidence(f"widget:{card}", _values(got)) if ok else ())


def _done(card: str, action: str, entry, ok: bool, shown: int | None = None) -> dict:
    """Require screen acceptance if mounted. A read answers at the door, a write by its end state."""
    from nucleo.circuit import spec
    if spec.door_only(spec.template_of(card.split("::", 1)[0], action)) and circuit.receipt_waits():
        return {"done": "met" if ok else "unmet"}
    if shown and circuit.receipt_waits() and circuit.order_done(shown).get("done") == "unmet":
        return {"done": "unmet", "why": "not_shown"}            # its card was refused the screen: nothing will report
    return circuit.receipt_done(entry, ok)


def _begun(got: ToolResult) -> ToolResult:
    """A question or handoff starts work without confirming it."""

    if not circuit.receipt_waits() or not isinstance(got.data, dict):
        return got
    return replace(got, data={**got.data, "done": "started" if got.status == "ok" else "unmet"})


def on_screen(card: str) -> bool:
    """Closing playback may leave the widget open. Report the actual canvas state."""
    return any(i == card or i.partition("::")[0] == card for i in _open())


# Bound each level and the complete receipt after ordering by receipt_answer.
RECEIPT_ITEMS, RECEIPT_CHARS, RECEIPT_MAX = 8, 400, 1200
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


# A playback repeat mode is data, never a gateway replay. Escape before measuring the receipt.
_HOST = frozenset(declared()["receipt_reserved"]) | {ACT_CLASS, ACT_HANDLE, REFUSED}


def _field(key, reserved):
    offset = 0
    while key.startswith("card_", offset):
        offset += 5
    return "card_" + key if key[offset:] in reserved else key


def receipt(card: str, res: dict, ok: bool, *, reserved=()) -> dict:
    """Fit declared answer fields first. Refusal reasons and open questions must survive intact."""
    fields = {_field(str(k), reserved): v for k, v in res.items() if k not in ("ok", "say", "say_args")}
    out: dict = {}
    first = declared()["receipt_answer"]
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
        out["asks"] = res["asks"]              # a question to him holds the answer's acts: never cut with the fields
    return out


def ran(key: str, asked: dict, verdict: str = "") -> dict:
    from nucleo.circuit import asker, ending, ledger, waits
    aid, gen = asked.get("ask_id"), asked.get("gen")
    first = asker.artefact(key)
    if ((first.get("claim") or {}).get("state") != "unknown" and first.get("state") == waits.APPROVED and first.get("result") is None and (verdict or first.get("decision")) == "yes"
            and (first.get("ask_id"), first.get("gen")) == (aid, gen) and waits.said_under_way((aid, gen), _owed(key, asked))):
        return {"answered": "yes", "done": "started"}
    done = (ledger.store().task_get(key) or {}).get("verdict")
    already = not done and ending.of(key).get("why") == "already_so"
    art = asker.artefact(key)
    replaced = art.get("ask_id") != aid or art.get("gen") != gen
    if not replaced and (art.get("claim") or {}).get("state") == "unknown":
        return {"answered": art.get("decision") or verdict, "done": "unverifiable", "outcome": "unknown"}
    if replaced and art.get("state") != "pending":
        return {"done": "unverifiable"}
    decided, changed = verdict or str(art.get("decision") or ""), __import__("nucleo.dispatch.confirm", fromlist=["x"]).CHANGED
    if replaced or decided not in ("yes", "no", changed):
        question = art if replaced else asked
        return {"asked": str(question.get("question") or ""), "ask_id": str(question.get("ask_id") or ""),
                "ask_gen": question.get("gen"), "says": "door", "answers": list(question.get("options") or [])}
    if decided == "no" or decided == changed:    # his no, or his words as a parked start's new order (started)
        return {"answered": decided, "done": "cancelled" if decided == "no" else "started"}
    res = art["result"] if isinstance(art.get("result"), dict) else {}
    retained = asked.get("retained") or {}
    if retained.get("kind") == "start" and res.get("ok"):
        return {"answered": "yes", "done": "started", "errand": True}
    if already and res.get("outcome") == "already":
        return {"answered": "yes", "outcome": "already", "done": "met"}
    if not done and gen and art.get("handed_gen") == gen:
        return {"answered": "yes", "done": "started"}
    # A widget returns raw data, including counts called done. Only its circuit row attests the write.
    card = str(retained.get("widget") or "")
    widget = card and not retained.get("kind")
    inner = res["result"] if not widget and isinstance(res.get("result"), dict) else res
    ok = inner.get("ok", True) is not False and not inner.get("error")
    return {"answered": "yes", "ran": receipt(card, inner, ok, reserved=_HOST if widget else ()),
            "done": done or (None if widget else inner.get("done")) or "unverifiable"}


def _owed(key: str, asked: dict):
    near = routing.said()

    async def owed(*, unknown=False) -> None:
        from nucleo.pulse import notices
        result = {"outcome": "unknown"} if unknown else ran(key, asked, "yes")
        if unknown or result.get("answered"):
            line = ran_line(result, asked, near)
            await notices.notify("zaelar", line, key=f"answer_ran:{asked['ask_id']}:{asked['gen']}", task_id="", kind="info")
    return owed


def ran_line(ran: dict, asked: dict, near: str, rest: str = "not_done") -> str:
    from nucleo.conversation_host.words import PackWords
    ret = asked.get("retained") or {}
    if ran.get("outcome") == "unknown":
        return PackWords().line("effect_unknown", near).format(what=PackWords().line("acted_what", near))
    if ran.get("asked") or ran.get("done") == "cancelled":   # no act to tell: the question, said again — or his no, in
        return str(ran.get("asked") or "") or PackWords().line("said_no", near)   # its own line (never a lost answer)
    act = {"act": "widget_action", "args": {"widget": ret.get("widget"), "action": ret.get("action")},
           "data": {**(ran.get("ran") or {}), "done": ran.get("done"), "outcome": ran.get("outcome")}}
    return PackWords().acted([act], near, rest)
