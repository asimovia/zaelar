"""The `Tools` port's local ACTS (INI-078 F2 step 1): an act the gateway reserved, carried to the door that already does
it — never rebuilt here.

Which acts exist, what each is for, its arguments and the door it goes to are declared data (`declared.json`, `acts`),
as the reads are; its class is DERIVED from its declared `act` (`tools_read.derive`): a local act is a write, and one
whose act is a leaving type of the event vocabulary would be refused by the gateway as held. Nine doors:

  canvas  `nucleo.acts.canvas.apply` — show, close, minimize, full screen, arrange — with the provenance `turn:<effect>`
          (the arbiter's «turn-owned» branch: the model's order on his sealed entry is the decision, no licence ladder)
  panel   the `panel` event the side panel obeys, on one of the tabs its schema declares (the panel is no widget)
  widget  ONE generic act (D-2, `acts_widget.py`): one of a widget's DECLARED actions, checked against its manifest, by the door
          every tap takes (`data_ops.dispatch_and_report`) on the engine's loop, by the mode the act declares — a
          `confirm` act asks his yes on its row through the one asker; an act that is work opens its task (C16); music
          and video are widgets like any other,
          their play, pause and load their cards' own actions. An act whose output lives in its card brings the card
  task    his errands: start, resume, reopen, stop (a timed row too, by its #n), sign in (`acts_tasks.py`)
  self    its name, how it listens, his rules and style, its own controls (`acts_self.py`)
  life    a widget built, deleted, restored or named, and pictures shown (`acts_life.py`)
  network his clusters and his friends' agents: join (asked), write, a collaboration's goal, share (`acts_network.py`)
  memory  a pill of his memory forgotten or corrected by its id (`acts_memory.py`)

The widget an act names is resolved against the CATALOGUE — every manifest, by id, name or declared alias
(`widgets.runtime`) — and narrowed to the card open on screen (`widgets.instances`): a widget nobody wrote code for is
covered as soon as it is installed. What cannot be resolved is a `failed` result naming what there is, never a guess;
two cards of one widget open is a question.
"""
from __future__ import annotations

import asyncio
from dataclasses import replace

from nucleo import circuit

from conversation.ports import (ACT_CLASS, ACT_HANDLE, ADD, COVER, EDIT, REFUSED, REMOVE, SOUND, TRANSIENT, ToolResult,
                                ToolSpec)
from nucleo.conversation_host import tools_read
from nucleo.conversation_host.declared import declared

ACTS: dict[str, dict] = dict(declared()["acts"])      # declared data, read once


def _owned_choices(path: str) -> list[str]:
    """The values an argument's OWNER declares (`module:attribute[.key]`): a tuple of `(value, meaning)` pairs, or a
    dict's keys — read from the owner, never copied into this file's data."""
    import importlib
    mod, _sep, attr = path.partition(":")
    obj = importlib.import_module(mod)
    for part in attr.split("."):
        obj = obj[part] if isinstance(obj, dict) else getattr(obj, part)
    return [str(v[0]) if isinstance(v, (tuple, list)) else str(v) for v in obj]


def _schema(a: dict) -> dict:
    """An act's schema, its arguments' `choices` filled from the modules that own them (`enum`)."""
    if not a.get("choices"):
        return a["schema"]
    import copy
    schema = copy.deepcopy(a["schema"])
    for arg, path in a["choices"].items():
        schema["properties"][arg]["enum"] = _owned_choices(path)
    return schema


def _on(a: dict) -> bool:
    """An act whose owner declares what must be running for it (`runs_with`: `module:function`) is in the turn's catalogue
    only while that runs: the model is never offered a door that is off (INI-103-T2). Stable while the install's state
    holds, so the cached catalogue moves only when that state does."""
    if not (path := a.get("runs_with")):
        return True
    mod, _, fn = str(path).partition(":")
    try:
        return bool(getattr(__import__("importlib").import_module(mod), fn)())
    except Exception as e:  # noqa: BLE001 — what cannot be read is not running: never offered
        return __import__("loguru").logger.debug(f"acts: {path} unread ({e!r})") or False


def catalog() -> list[ToolSpec]:
    return [ToolSpec(name, _schema(a), act=a["act"], effect_class=tools_read.derive(a["act"], False), about=a["about"])
            for name, a in ACTS.items() if _on(a)]


def _open() -> list[str]:
    from server.voice_api import open_instances
    return [str(i) for i in open_instances() if str(i)]


def _resolve(name: str, open_ids: list[str], *, named_only: bool) -> dict:
    """The widget a name means: `{"id"}`, `{"system"}` (a surface of the side panel), `{"ask": [ids]}` or `{}`."""
    from widgets import runtime
    n = str(name or "").strip()
    if not n:
        return {}
    if runtime.get(n.split("::", 1)[0].lower()) is not None:
        return {"id": n if "::" in n else n.lower()}
    if named_only and (wid := runtime.identify_named(n, open_ids=open_ids)):
        return {"id": wid}
    got = runtime.identify(n, open_ids=open_ids) or {}
    if got.get("match") and not named_only:
        return {"id": str(got["match"])}
    if got.get("system"):
        return {"system": str(got["system"])}
    asks = [str(c.get("id") if isinstance(c, dict) else c) for c in got.get("candidates") or []] \
        if got.get("ambiguous") else []
    return {"ask": [a for a in asks if a]} if any(asks) else {}


def _card(base: str, open_ids: list[str]) -> dict:
    """The card on screen for a widget: its one open instance, the base when none; two open is a question."""
    from widgets import instances
    if "::" in base:
        return {"id": base}
    live = instances.instances_of(base, open_ids)
    return {"id": live[0]} if len(live) == 1 else ({"ask": live} if len(live) > 1 else {"id": base})


def _front(open_ids: list[str]) -> str:
    from nucleo import canvas_focus
    return canvas_focus.last_turn_card(open_ids) or (open_ids[0] if len(open_ids) == 1 else "")


def _catalogue_ids() -> list[str]:
    from widgets import runtime
    return sorted(str(w.get("id")) for w in runtime.catalog() if w.get("id"))


def _not_found(name: str) -> ToolResult:
    return ToolResult("failed", {"reason": "no_such_widget", "named": name, "widgets": _catalogue_ids()})


def _asked(wid: str, action: str, payload: dict | None, question: str, more: dict | None = None, **kw) -> ToolResult:
    """An act of the manager that waits for his yes: its question on its row through the one consent entry
    (`consent_ask.ask_consent`) — the same act asked again is the question that already waits — or, with no row to
    hold it, nothing is asked and nothing runs. The one receipt of every such act (a card's, a card's delete or restore,
    a cluster's): its question is the line the gate says (`says: door`), tied to its row (`ask_id`) — the model words
    nothing about an act that waits."""
    from nucleo.circuit import asked_last
    from nucleo.request import consent_ask
    row, ask_id = consent_ask.ask_consent(wid, action, payload, question, **kw)
    if not row:
        return ToolResult("failed", {"reason": "no_row_to_ask_on"})
    return ToolResult("ok", {**(more or {}), **asked_last.question(ask_id), "says": "door", "waits_for": "his yes"})


def _which(ids: list[str]) -> ToolResult:
    return ToolResult("failed", {"reason": "which_one", "candidates": ids})


#: the screen orders each reservation sent (`turn:<effect_id>` → seqs): what `HostTools.receipt` reconciles by
_SENT: dict[str, list[int]] = {}
_SENT_MAX = 256


def _sent(src: str, seq) -> None:
    if seq:
        _SENT.setdefault(src, []).append(int(seq))
        while len(_SENT) > _SENT_MAX:
            _SENT.pop(next(iter(_SENT)))


#: the end state each reservation's act opened (`effect_id` → its circuit entry): what `HostTools.attest` re-reads
_ENDS: dict[str, dict] = {}


def _kept(effect_id: str | None, entry: dict | None) -> None:
    if effect_id and entry:
        _ENDS[effect_id] = entry
        while len(_ENDS) > _SENT_MAX:
            _ENDS.pop(next(iter(_ENDS)))


def _order(op: str, wid: str, src: str, **extra) -> int | None:
    """One order through the canvas door: its `seq` in the screen ledger, None when the door refused it."""
    from nucleo.acts import canvas
    seq = canvas.apply_seq(op, wid, src=src, **extra)
    _sent(src, seq)
    return seq


def _apply(op: str, wid: str, src: str, **extra) -> ToolResult:
    """One order to the canvas; its receipt is the screens' answer to it (`circuit.order_done`)."""
    if (seq := _order(op, wid, src, **extra)) is None:
        return ToolResult("rejected", {"op": op, "widget": wid or None, "reason": "the canvas door refused it",
                                       **({"done": "unmet"} if circuit.receipt_waits() else {})})
    return ToolResult("ok", {"op": op, "widget": wid or None, **circuit.order_done(seq)})


def _panel(action: str, tab: str, src: str, connector: str = "") -> ToolResult:
    """The side panel's order, recorded in the screen ledger like the canvas's and answered by the screen that asked
    with what its panel shows after it (`circuit.order_done`)."""
    from nucleo.acts import canvas
    from voice.observer import emit
    extra = {"tab": tab, "src": src, **({"connector": connector} if connector else {})}
    extra["seq"] = seq = canvas._issue(action, tab, extra, kind="panel")
    _sent(src, seq)
    emit("panel", action, extra=extra)
    return ToolResult("ok", {"panel": tab, "action": action, **({"connector": connector} if connector else {}),
                             **circuit.order_done(seq)})


def _live_work(cards: list[str]) -> list[str]:
    """The live work closing `cards` would kill or hide: what runs without sounding by its declared stop (a countdown,
    `state_render.stops_now`: `timer: phase=running`; a card that sounds stops with its card, so it is never live
    work), the browser's driving tabs, or an errand delivering into one of these sheets — an unrelated worker never
    counts. Unreadable is live (fail-closed: the model says it or asks)."""
    try:
        from widgets import producers, state_render
        sounding = set(producers.all_specs())
        running = [f"{b}: {now}" for b in dict.fromkeys(c.split("::", 1)[0] for c in cards) if b not in sounding
                   for inst, _act, now in state_render.stops_now(b) if inst.split("::", 1)[0] == b
                   and (inst in cards or b in cards)]
        if running:
            return running
        if any(c.split("::", 1)[0] == "navegador" for c in cards):
            from widgets.navegador.tasks import store
            return [str(t) for t in store.active_ids()]
        sheets = [c for c in cards if c.split("::", 1)[0].startswith("results")]
        from nucleo.dispatch import registry
        return ["results"] if sheets and registry.sheets_have_live_work(sheets) else []
    except Exception:  # noqa: BLE001
        return ["unknown"]


def _every(mode: str, open_ids: list[str], src: str) -> ToolResult:
    """`widget: "all"`: every open card one step down (`minimize`), or the one bulk close — its spare, its scope from
    his words, never a card with live work behind it, `ok` only when it closed something, and its OWN receipt."""
    if mode == "minimize":
        sent = {c: _order("minimize", c, src) for c in open_ids}
        done = [c for c, seq in sent.items() if seq is not None]
        seqs = [sent[c] for c in done]
        return ToolResult("ok", {"op": "minimize", "widget": "all", "cards": done, **circuit.order_done(seqs)}) if done \
            else ToolResult("failed", {"reason": "nothing_open"})
    busy = {c: w for c in (open_ids or ["navegador"]) if (w := _live_work([c]))}
    if busy and not open_ids:                # an unknown canvas: the bare close-all would take the live card too
        return ToolResult("failed", {"reason": "live_work", "widget": "all", "tasks": sorted({*sum(busy.values(), [])})})
    from nucleo.acts import bulk_close
    from nucleo.conversation_host import routing
    from voice import interrupt_grammar
    from voice.observer import emit
    said = routing.said()
    bulk_close.take_last()                   # an older close's record is never this one's receipt
    bulk_close.close_all(emit, src=src, text=said, said=said[:160], scope=interrupt_grammar.close_scope(said),
                         keep=list(busy))
    last = bulk_close.take_last()
    if not last or (open_ids and not last["closed"]):
        return ToolResult("failed", {"reason": "nothing_closed", "widget": "all", "kept": list(busy)})
    for seq in last["seqs"]:
        _sent(src, seq)
    proof = circuit.order_done(last["seqs"])
    closed, line = bulk_close.confirmed(last, proof)
    if closed is None or proof.get("done") in ("unmet", "unverifiable"):
        done = "unverifiable" if closed is None else proof["done"]
        return ToolResult("failed", {"widget": "all", "reason": "close_unverified", "done": done, "closed": [], "kept": list(busy)})
    return ToolResult("ok", {"op": "close", "widget": "all", "closed": closed,
                             **({"live_work": busy} if busy else {}), **({"say": line, "says": "door"} if line else {}),
                             **proof})


def _canvas(op: str, args: dict, src: str) -> ToolResult:
    if op == "arrange":
        return _apply("arrange", "", src)
    open_ids = _open()
    name = str(args.get("widget") or "").strip()
    if op == "close" and name.lower() == "all":
        return _every(str(args.get("mode") or ""), open_ids, src)
    if op == "show":
        got = _resolve(name, open_ids, named_only=True)
        if got.get("system"):
            from nucleo.self import catalogs
            tab = catalogs.wall_tab_for(got["system"], name)
            return _panel("open", tab, src) if tab else _not_found(name)
        if got.get("ask"):
            return _which(got["ask"])
        if not got.get("id"):
            return _not_found(name)
        from widgets import instances
        return _apply("show", instances.show_id(got["id"], open_ids), src)
    if op == "fullscreen" and str(args.get("mode") or "") == "off":
        from nucleo.acts import show_target
        got = _resolve(name, open_ids, named_only=False) if name else {"id": show_target.at_full_screen()}
        if got.get("ask"):
            return _which(got["ask"])
        return _apply("fullscreen", str(got.get("id") or ""), src, on=False)   # no id: whichever covers the screen
    got = _resolve(name, open_ids, named_only=False) if name else {"id": _front(open_ids)}
    if got.get("ask"):
        return _which(got["ask"])
    if not got.get("id"):                    # never an empty id: a close with none closes EVERY card
        return _not_found(name) if name else _which(open_ids)
    card = _card(got["id"], open_ids)
    if card.get("ask"):
        return _which(card["ask"])
    if op == "close":
        from widgets import screen_doc
        if (not open_ids and circuit.receipt_waits() and args.get("mode") != "minimize"
                and screen_doc.open_ids() == [] and not screen_doc.panel_over()):
            return ToolResult("ok", {"op": op, "widget": card["id"], "done": "met", "why": "not_open"})
        if open_ids and card["id"] not in open_ids:      # the canvas reported, and it is not there: never «done»
            return ToolResult("failed", {"reason": "not_on_screen", "widget": card["id"], "open": open_ids})
        if (busy := _live_work([card["id"]])) and str(args.get("mode") or "") != "minimize":
            return ToolResult("failed", {"reason": "live_work", "widget": card["id"], "tasks": busy})
        return _apply("minimize" if str(args.get("mode") or "") == "minimize" else "close", card["id"], src)
    if card["id"] not in open_ids:
        _order("show", card["id"], src)      # full screen over a closed widget opens it first, as the old path did
    return _apply("fullscreen", card["id"], src, on=True)


def _choices(spec: dict, arg: str) -> list[str]:
    """The values an act's argument declares (its schema's `enum`)."""
    return list(((spec.get("schema") or {}).get("properties") or {}).get(arg, {}).get("enum") or [])


def run(name: str, args: dict, effect_id: str | None) -> ToolResult:
    """One reserved act at its door. `effect_id` is its reservation: the act's provenance on the canvas."""
    spec = ACTS.get(name)
    if spec is None:
        return ToolResult("rejected", {"reason": "unknown_tool", "tool": name})
    args = args if isinstance(args, dict) else {}
    src = f"turn:{effect_id or name}"
    if spec["door"] in ("widget", "task", "self", "life", "network", "memory"):   # their own doors, awaited by `HostTools.call`
        return ToolResult("rejected", {"reason": "not a canvas or panel act", "tool": name})
    if spec["door"] == "panel":
        from nucleo.self import catalogs
        action = "close" if str(args.get("action") or "") == "close" else "open"
        tab, tabs = str(args.get("panel") or "").strip().lower(), _choices(spec, "panel")
        if tab not in tabs:                      # the declared tabs are the only ones: never a guess at another
            return ToolResult("failed", {"reason": "no_such_tab", "panel": tab, "tabs": tabs})
        cx = catalogs.canon_connector(args.get("connector")) if args.get("connector") and action == "open" else ""
        return _panel(action, tab, src, cx)
    return _canvas(spec["op"], args, src)


def _with_done(name: str, got: ToolResult) -> ToolResult:
    """Every act's receipt carries `done` (F-A): its door's own reading (the screens' answer, the card's end state), or
    what the act declares it is judged by (`done_when` in `declared.json`): a door that re-reads what it wrote or takes
    the provider's acceptance (`door`) → met when it took it; an act that only begins (`started`: it asks, it opens a
    task) or a screen order no screen answers yet (`screen`) → started; nothing to read (`unreadable`) → unverifiable.
    A refused act is unmet. Reads carry none; with the switch off, the receipt as it was."""

    data = getattr(got, "data", None)
    if name not in ACTS or not isinstance(data, dict) or "done" in data or not circuit.receipt_waits():
        return got
    if got.status != "ok" or data.get("no_task") is True:  # A routing answer did not start an assignment.
        return replace(got, data={**got.data, "done": "unverifiable" if got.status == "unknown" else "unmet"})
    by = ACTS[name].get("done_when") or {}
    done = "met" if "door" in by else "unverifiable" if "unreadable" in by or not by else "started"
    return replace(got, data={**got.data, "done": done})


def act_class(name: str, args: dict) -> str:
    """What the act does to an object, read from its owner: a widget action's protocol class
    (`validator_protocol.class_of`), else the declared act's own `class` (`declared.json`). '' when the owner declares
    none, or more than one."""
    if ACTS.get(name, {}).get("door") == "widget":
        from widgets import read as widget_read, runtime, validator_protocol
        named, action = str(args.get("widget") or "").strip(), str(args.get("action") or "").strip()
        try:
            base = str(widget_read.resolve(named) or named).split("::", 1)[0].strip().lower()
            got = validator_protocol.class_of(runtime.get(base) or {}).get(action, set())
        except Exception:  # noqa: BLE001 — a manifest unread declares no class: the receipt carries none
            got = set()
    else:                                   # any other declared act: the class its declaration names
        got = {str(ACTS.get(name, {}).get("class") or "")} - {""}
    return next(iter(got)) if len(got) == 1 and got <= ({ADD, EDIT, REMOVE} | TRANSIENT) else ""


def act_handle(data: dict) -> str:
    """The handle of the object an act touched, from its door's receipt (or the `receipt` inside it) — ONE precedence
    for every door: its #n (`num`, or the task door's `task`), else its row, else its id."""
    for where in (data, data.get("receipt") if isinstance(data.get("receipt"), dict) else {}):
        for key in ("num", "task"):             # a numbered object's #n: the task door names it `task`
            if isinstance(where.get(key), (str, int)) and str(where[key]).lstrip("#").isdigit():
                return f"#{str(where[key]).lstrip('#')}"
        for key in ("row", "id"):
            if isinstance(where.get(key), (str, int)) and not isinstance(where.get(key), bool) and str(where[key]).strip():
                return str(where[key]).strip()
    return ""


def _classed(name: str, args: dict, got: ToolResult) -> ToolResult:
    """Every act's receipt carries what the package reads it by, never an act's name: its `act_class` when its owner
    declares one, its handle (`act_handle`) when the door returned one, and on a refusal the door's code (`refused`)."""

    data = getattr(got, "data", None)
    if name not in ACTS or not isinstance(data, dict) or ACT_CLASS in data or not circuit.receipt_waits():
        return got
    stamp = {ACT_CLASS: act_class(name, args if isinstance(args, dict) else {}), ACT_HANDLE: act_handle(data),
             REFUSED: str(data.get("error") or data.get("reason") or "") if got.status != "ok" else ""}
    stamp = {k: v for k, v in stamp.items() if v and k not in data}
    return replace(got, data={**data, **stamp}) if stamp else got


def _unsaid(got: ToolResult) -> ToolResult:
    """An act whose effect was not read back met carries no line of its own: its door's `say` speaks for a done act, and
    beside `done: unmet` the model copied it («I'm turning the volume up» over a volume that never moved). The receipt
    keeps the verdict and its `why`; the model words what happened. An act that only handed his words on (`says:
    cover`) carries no line: the mark stays. So does a card's own question (`verdict: asked`): it claims nothing done."""
    data = getattr(got, "data", None)
    if not isinstance(data, dict) or data.get("done") in (None, "met") or data.get("says") in (COVER, SOUND) \
            or data.get("asked") or data.get("verdict") == "asked" or not ({"say", "says"} & set(data)):
        return got                          # a question (his yes, or what the card lacks): its door says it
    return replace(got, data={k: v for k, v in data.items() if k not in ("say", "says")})


class HostTools:
    """The switched session's `Tools`: the reads (`tools_read.ReadTools`) and the local acts, ONE catalogue."""

    @staticmethod
    def expiry_class(name: str, args: dict) -> str:
        """A transient request may still return a lasting result that belongs in history."""
        return ACTS.get(name, {}).get("expiry_class") or act_class(name, args)

    def __init__(self, reads: tools_read.ReadTools | None = None) -> None:
        self._reads = reads or tools_read.ReadTools()

    def catalog(self) -> list[ToolSpec]:
        return self._reads.catalog() + catalog()

    def receipt(self, effect_id: str) -> str | None:
        """How an act whose outcome is unknown ended, when its own door can tell: the screens' answer to the orders its
        reservation sent (`turn:<effect_id>`, the screen ledger) — done or nothing to do: `provider_accepted`; refused:
        `rejected`. None: no answer, and the manager's deadline decides (`unresolved`)."""
        from widgets import screen_orders
        got = [screen_orders.outcome(seq) for seq in _SENT.get(f"turn:{effect_id or ''}", ())]
        if "refused" in got:
            return "rejected"
        return "provider_accepted" if got and all(g == "confirmed" or g.startswith("noop:") for g in got) else None

    def sounds(self, name: str, args: dict) -> bool:
        """Does this call START what he hears — a widget action its manifest declares a producer's (`runtime.produce`)?
        Then nothing of ours is said before it (INI-042 H5): the sound is the answer. Read from the declaration only."""
        if name != "widget_action" or not isinstance(args, dict):
            return False
        try:
            from widgets import producers, read as widget_read
            wid = widget_read.resolve(str(args.get("widget") or "").strip())
            return bool(wid) and producers.starts_production(wid.split("::", 1)[0], str(args.get("action") or ""))
        except Exception as e:  # noqa: BLE001 — unreadable: the cover goes as before, said in the log
            import logging
            logging.getLogger("zaelar.conversation_host").debug(f"sounds: the producer could not be read ({e!r})")
            return False

    def attest(self, effect_id: str) -> str | None:
        """The verdict of the act this reservation took out, read NOW where its end state lives, without waiting:
        `relieved` when a later order of his, in another turn, changed it (`circuit.relieved`); else `met`, `unmet`, or
        None when nothing can be read now (no end state kept, or unreadable) — never a verdict guessed."""
        from conversation.ports import RELIEVED
        from nucleo.circuit import spec
        entry = _ENDS.get(effect_id or "")
        if entry is None:
            return None
        if circuit.relieved(entry):
            return RELIEVED
        return {True: "met", False: "unmet"}.get(spec.attest(entry))

    async def call(self, name: str, args: dict, *, effect_id: str | None, idempotency_key: str | None,
                   deadline_mono_ms: int) -> ToolResult:
        """Every act runs in the trace of the turn in course (`turns.current`): what it starts — an errand, a send —
        carries the order's flow, never a flow of its own (R-1)."""
        from contextlib import nullcontext
        from nucleo.conversation_host import route, turns
        from voice import trace
        tid = turns.current()
        with trace.scope(tid) if tid else nullcontext():
            got = await self._call(name, args, effect_id=effect_id, idempotency_key=idempotency_key,
                                   deadline_mono_ms=deadline_mono_ms)
        got = _classed(name, args, _unsaid(_with_done(name, got)))
        route.acted(name, args if isinstance(args, dict) else {}, getattr(got, "status", ""),   # S1: what it did
                    getattr(got, "data", None))
        return got

    async def _call(self, name: str, args: dict, *, effect_id: str | None, idempotency_key: str | None,
                    deadline_mono_ms: int) -> ToolResult:
        if name not in ACTS:
            return await self._reads.call(name, args, effect_id=effect_id, idempotency_key=idempotency_key,
                                          deadline_mono_ms=deadline_mono_ms)
        try:
            if ACTS[name]["door"] == "widget":
                from nucleo.conversation_host.acts_widget import widget_act
                return await widget_act(args, effect_id)
            if ACTS[name]["door"] == "network":
                from nucleo.conversation_host import acts_network
                return await acts_network.run(ACTS[name]["op"], args)
            if ACTS[name]["door"] == "memory":
                from nucleo.conversation_host import acts_memory
                return await asyncio.to_thread(acts_memory.run, ACTS[name]["op"], args)
            if ACTS[name]["door"] == "life":
                from nucleo.conversation_host import acts_life
                return await asyncio.to_thread(acts_life.run, ACTS[name]["op"], args, effect_id)
            if ACTS[name]["door"] == "self":
                from nucleo.conversation_host import acts_self
                return await asyncio.to_thread(acts_self.run, ACTS[name]["op"], args)
            if ACTS[name]["door"] == "task":
                from nucleo.conversation_host import acts_tasks
                return await asyncio.to_thread(acts_tasks.run, ACTS[name]["op"], args)
            return await asyncio.to_thread(run, name, args, effect_id)
        except Exception as e:  # noqa: BLE001 — an act whose door raised: we do not know it went, the gateway says so
            return ToolResult("unknown", {"tool": name, "error": f"{type(e).__name__}: {str(e)[:160]}"})
