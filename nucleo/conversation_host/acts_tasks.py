"""Manager task actions. The manager selects the owner and hands over his original words."""
from __future__ import annotations

import logging
import re

from conversation.ports import COVER, ToolResult
from nucleo.circuit import asked_last
from nucleo.conversation_host import declared, routing
from conversation.manager.before_model import observation, receipts


def errand_context(args: dict) -> dict:
    from nucleo.conversation_host import acts_life, turns
    from nucleo.request import kind as _kind
    said = routing.said()
    ctx: dict = {"origin": "conversation", **({"heard": said, "said": said} if said else {})}
    turn = observation.get() or {}  # run_batch builds this only from the user's envelopes, never the tool args
    if turn.get("iv") and said and said == turn.get("words"):
        ctx["operator_iv"] = turn["iv"]
    ctx.update({"entered": turn["entered"]} if turn.get("entered") else {})   # its words' inbox seal: order of entry
    if run := turns.run_in_course():     # its sibling calls of this run are other tasks, never a duplicate of this one
        ctx["run"] = run
    for arg, key in (("kind", _kind.KEY), ("class", "errand_class")):
        if choice := str(args.get(arg) or "").strip():
            ctx[key] = {"choice": choice, "confidence": 1.0}
    if surface := str(args.get("surface") or "").strip():
        ctx["surface"] = surface
    wid, act = str(args.get("widget") or "").strip(), str(args.get("action") or "").strip()
    if wid and act and _worker_may(wid, act):
        # the declared action it starts with, by NAME: never its values — the worker composes them from his words (C16)
        ctx["first_act"] = {"widget": wid, "action": act}
    return acts_life.born_with(ctx, args)       # widget work is born with the widget it builds


def _worker_may(wid: str, act: str) -> bool:
    """The first action must be available to workers through the bridge."""
    from nucleo.cli import worker_policy as wp
    return wp.classify_act("widget_data", {"widget_id": wid.split("::", 1)[0], "action": act, "payload": {}}) != wp.DENY


def direct_instead(args: dict) -> ToolResult | None:
    """Return a direct action with its fields and the task contract for a composite request."""
    from nucleo.conversation_host.acts_widget import _offered
    from widgets import actions as wactions, brief, read as widget_read
    named, action = str(args.get("widget") or "").strip(), str(args.get("action") or "").strip()
    wid = widget_read.resolve(named) if named and action else None
    offered = _offered(wid.split("::", 1)[0]) if wid else {}
    if action not in offered or not wactions.direct(offered[action], action, offered):
        return None
    return ToolResult("ok", {"runs_as": "direct", "no_task": True, "widget": wid.split("::", 1)[0], "action": action,
                             "scope": declared.declared()["acts"]["start_task"]["schema"]["properties"]["action"]["description"],
                             "call": "widget_action", "fields": brief._payload_keys({action: offered[action]})})


def _start(args: dict) -> ToolResult:
    """CRIT-C16 🔒 · A task is opened only by the model's call, never by his words — and never started in two places.
    — nodes 13.161, 13.185"""
    from nucleo.acts import errand
    from nucleo.conversation_host import acts_amend, acts_life
    if not (request := str(args.get("request") or "").strip()):
        return ToolResult("failed", {"reason": "no_request"})
    if which := str(args.get("amends") or "").strip():
        return acts_amend.amend(which, args, request)
    if (direct := direct_instead(args) or acts_life.name_it(args)) is not None:
        return direct      # the open row his words are the order of (nothing opens), a direct act, a tie of his
    from nucleo.dispatch import confirm
    ctx = errand_context(args)
    # A model may re-punctuate a whole order. Only the source owns those boundaries. Never expand a subtask.
    if ctx.get("operator_iv") and (tokens := re.findall(r"\w+", request.casefold())) and tokens == re.findall(r"\w+", ctx["said"].casefold()):
        request = ctx["said"]
    if (row := confirm.building(str(ctx.get("widget") or ""))):     # one row per widget: his words go to that row
        if (held := numbered(row)) is not None and held.get("state") in __import__("nucleo.queue", fromlist=["x"]).ARCHIVED:   # ORDER
            return _reopen_it(held, routing.said() or request)
        return _say_one(row, {"text": request})
    from nucleo.request import asked, consent_ask, kind as _kind
    from nucleo.switchboard import board
    if consent_ask.declared_answer(routing.said()) and any(p.get("question") for p in board.open_processes()):
        # a bare yes or no while a task waits on a question is that task's answer (`task_say`), never an order
        return ToolResult("ok", {"no_task": True, "why": "his words this turn are an answer, not an order: hand them "
                                 "to the open task they answer (task_say); nothing new is started"})
    suggestion = routing.take_suggestion()   # our line just before: its acceptance starts THAT suggestion, by identity, never other work this call names
    if suggestion and asked.read(routing.said(), "start_task", suggestion=suggestion) == asked.REQUESTED:
        request, ctx = suggestion, {**ctx, "accepted": "suggestion"}
    elif not routing.said() or _kind.judged(ctx) and asked.read(routing.said(), "start_task") != asked.REQUESTED:
        # no words of his this turn: no order. CRIT-C4 only reads them: elsewhere the act that changes the world asks
        # his yes at its own door, so the model's call decides (INI-103-T2)
        return ToolResult("refused", {"reason": NOT_ASKED})
    # a class that asks before it starts (money: `errand.asks_first`) is asked HERE, as the line of this turn, tied to
    # its row — never «on it» now and a notice later that he may not hear (his first yes then found no question)
    cls = errand.class_of(ctx.get("errand_class"), request)
    if errand.asks_first(cls, confirmed=False, verdict=ctx.get("errand_class")):
        from nucleo import danger
        q = danger.confirm_question(request, cls=cls)
        ask_id = confirm.require_consent(request, context=ctx, question=q)
        return ToolResult("ok", {**asked_last.question(ask_id), "says": "door", "waits_for": "his yes"}) \
            if ask_id else ToolResult("failed", {"reason": "no_row_to_ask_on"})
    tid = errand.escalate_to_slowbrain(request, context={**ctx, _kind.SURE: True})
    if not tid:                                    # stopped (⏻): its door says so; the reply never says it is on it
        return ToolResult("rejected", {"reason": STOPPED if _stopped() else "the errand door did not start it"})
    num = __import__("nucleo.circuit.ledger", fromlist=["x"]).number_of(tid)    # THE number of the task, never `tid`
    return ToolResult("ok", {**({"task": f"#{num}"} if num else {}), "started": request[:160], "says": COVER})


def numbered(which) -> dict | None:
    """Resolve an open or ended row by number or row ID. Never guess from a dispatch key."""
    from nucleo.circuit import ledger
    w = str(which or "").strip().lstrip("#")       # a number is its #n, anything else its uid: never one tried as the other
    row = (ledger.store().task_by_num(w) if w.isdigit() else ledger.store().task_get(w)) if w else None
    if row and __import__("nucleo.circuit.later", fromlist=["x"]).mine(row):   # a timed row (INI-090 S1): no lane
        return row
    return row if row and row.get("owner") and row.get("owner") != __import__("nucleo.queue", fromlist=["x"]).CONVERSATION else None


NOT_ASKED = "his words did not ask for this: nothing started. Resolve doubt in conversation."
STOPPED = "the agent is stopped (⏻): it was NOT started — never say you are on it; it starts once he switches it on"
UNCONFIRMED = 'his words were not a yes to it: `not_done` did NOT run and its question is closed — do what his words ask now, with the act that does it; never ask that question again'
NOTED = "noted on the task: it is brought back to read his words — never say they were passed on to a worker"
_stopped = lambda: __import__("nucleo.runstate", fromlist=["x"]).stopped()   # noqa: E731


def _not_open(which) -> ToolResult:
    """A number that is not open: the act fails and gives OPEN back, so the model corrects itself in the next step."""
    from nucleo.conversation_host import open_block
    return ToolResult("failed", {"reason": "not_open", "asked_for": str(which or ""), "open": open_block.text()})


def _session_of(uid: str) -> str:
    from nucleo import dispatch
    return next((k for k, rec in dispatch._SESSIONS.items() if getattr(rec, "uid", "") == uid
                 and rec.status in dispatch.LIVE_SESSION_STATES), "")


def _stop(args: dict) -> ToolResult:
    from nucleo import dispatch
    which = str(args.get("task") or "").strip()
    if not which:
        return ToolResult("failed", {"reason": "which_task"})
    row = numbered(which)
    if row is None and which.lower() not in ("all", "*"):
        return _not_open(which)
    # A worker that accepted this intervention owns its interpretation until the next turn.
    handed = (observation.get() or {}).get("recorded_rows")
    if handed and (row is None or row["id"] in handed):
        return ToolResult("refused", {"reason": "already_handed", "task": which, "stopped": []})
    from nucleo.circuit import later
    if row is not None and later.mine(row):        # a timed row: its receipt is the row and its clock, read back
        got = later.stop(str(row["id"]))
        return ToolResult("ok", {"stopped": [got["task"]], "receipt": got}) if got["ok"] else \
            ToolResult("failed", {"reason": got.get("error") or "not_stopped", "receipt": got})
    if row is not None and not (key := _session_of(str(row["id"]))):   # nothing runs it: it leaves the queue now
        ok = __import__("nucleo.dispatch.control", fromlist=["x"]).cancel_row(str(row["id"])) == "cancelled"
        return ToolResult("ok" if ok else "failed", {"stopped": [f"#{row['num']}"]} if ok else {"reason": "refused"})
    sessions = {} if row else {k: getattr(r, "uid", "") for k, r in list(dispatch._SESSIONS.items())}
    tids = dispatch.cancel_soon(key, expected=row["id"]) if row else dispatch.cancel_soon(which)
    routing.stopped(tids, row, sessions)
    __import__("nucleo.request.stop_row", fromlist=["x"]).stopped_by_his_turn(tids, words=routing.said())
    if not tids and row is None:                 # «all» with nothing running: a fact to say, never a failure
        return ToolResult("ok", {"stopped": [], "nothing_running": True})
    return ToolResult("ok" if tids else "failed", {"stopped": tids} if tids else {"reason": "no_such_task"})


def _sign_in(args: dict) -> ToolResult:
    from nucleo.request import web_login
    if str(args.get("done") or "").lower() in ("true", "1", "yes"):
        tid = web_login.finish()
        return ToolResult("ok" if tid else "failed", {"resumed": True} if tid else {"reason": "nothing_waited"})
    site = str(args.get("site") or "").strip()   # the browser card's id never reaches the model: it names no row
    tid = web_login.start(site)
    return ToolResult("ok" if tid else "failed", {"opened_for": site} if tid
                      else {"reason": "no_site_recognised", "site": site})


def _note(args: dict) -> ToolResult:
    """Return the support row receipt so the timeline can track amendments."""
    from nucleo.input import support_note
    note = str(args.get("note") or "").strip() or routing.said()
    sent = support_note.spoken(note, said=routing.said(), kind=str(args.get("kind") or "issue").strip().lower(),
                               amends=str(args.get("amends") or "").strip())
    if not sent or not sent.get("ok"):
        return ToolResult("failed", {"kept": True, "sent": False, "reason": sent.get("error") or "send_failed"} if sent
                          else {"reason": "no_note"})
    row = str(sent.get("id") or "")
    return ToolResult("ok", {"sent": True, **({"row": row} if row else {}), **({"updated": True} if sent.get("updated") else {})},
                      receipt={"row": row, "title": note[:160]} if row else None)


def _say(args: dict) -> ToolResult:
    """Freeze the selected waits for a mute. Only an ordinary delivery may answer a question."""
    from nucleo.switchboard import board
    asked = args.get("task")
    which = [str(w).strip() for w in (asked if isinstance(asked, list) else re.split(r"[\s,;]+", str(asked or ""))) if str(w).strip()]
    selected = board.open_processes() if args.get("mute_reminders") else None
    batch = [w.lower() for w in which] in (["all"], ["*"])
    if batch:
        which = [str(p["key"]) for p in (selected if selected is not None else board.open_processes()) if p.get("question")]
    got = [_say_one(w, args, selected, single=not batch and len(which) == 1) for w in which] or [_not_open(str(asked or ""))]
    if len(got) == 1:
        return got[0]
    ok = [g for g in got if g.status == "ok" and "not_done" not in g.data]
    if args.get("mute_reminders"):
        failed = [g.data for g in got if g not in ok]
        return ToolResult("failed" if failed else "ok", {"muted": [g.data.get("muted") for g in ok], "not_taken": failed})
    out = {"tasks": [g.data.get("task") for g in ok], "delivered": bool(ok),
           **({"declined": True} if any(g.data.get("declined") for g in got) else {}),
           **({"not_taken": [g.data for g in got if g not in ok]} if len(ok) < len(got) else {})}
    return ToolResult("ok", {**out, **({"says": COVER} if len(ok) == len(got) else {})}) if ok else ToolResult("failed", out)


def _say_one(which: str, args: dict, selected=None, *, single=False) -> ToolResult:
    from nucleo.switchboard import act, board
    row = numbered(which)
    if row is not None and row.get("state") in __import__("nucleo.queue", fromlist=["x"]).ARCHIVED:
        return _ended_row(row)            # words to an ENDED task relaunch nothing: only `reopen` does (INI-083 N17/N18)
    key = str(row["id"]) if row else which.lstrip("#")  # Only the row survives a session or question change.
    p = board.resolve(key, row, selected)
    if not p and row and row.get("state") == board.WAITING and row.get("ask_id"):
        return routing.unresolved(which, row, "retry")
    uid = key if row or p else None
    if uid and uid in (observation.get() or {}).get("stopped_rows", ()):
        return ToolResult("refused", {"reason": "already_stopped", "task": which, "delivered": False})
    from nucleo.circuit import asker
    art = asker.artefact(str(p["key"])) if p and p.get("ask_id") else {}
    # Question controls have no target on a running row. Preserve a directed revision, never a batch mute.
    live = single and p and p.get("state") == board.RUNNING and p.get("dispatch") and not p.get("ask_id")
    revision = live and args.get("reads") == act.CHANGES and routing.said().strip()
    # a mute never swallows nor fails what the same call carries (`again`, his answer); with his answer it is moot
    muted = not revision and args.get("mute_reminders") and not args.get("is") and bool(p and p.get("state") == board.WAITING and p.get("ask_id")
            and p["ask_id"] == art.get("ask_id") and (not row or p["key"] == row["id"]) and p.get("gen") == art.get("gen")
            and asker.keep(p["key"], {**art, "reminder": {"enabled": False}}, waiting=True))
    if not revision and args.get("mute_reminders") and args.get("again") not in (True, "true") and not args.get("is"):
        return ToolResult("ok", {"muted": p["ask_id"]}) if muted else ToolResult("failed", {"task": which, "delivered": False})
    if not revision and args.get("again") in (True, "true"):     # its waiting question, said again by its door by its id (INI-083 H5c)
        if not (p and p.get("question")):
            return _not_open(which)
        return ToolResult("ok", {"task": f"#{row['num']}" if row else which, **asked_last.again(p)})
    if uid and uid in (observation.get() or {}).get("recorded_rows", ()):
        return ToolResult("ok", {"task": which, "delivered": True, "says": COVER})
    if p is None:                        # his yes already ran its act: the row follows its receipt, nothing to pass on
        if row is not None and row.get("phase") == __import__("nucleo.queue", fromlist=["x"]).FOLLOWING:
            return ToolResult("ok", {"task": f"#{row['num']}", "title": row.get("title"), "already_approved": True})
        from nucleo import dispatch      # an open task no process carries right now: his words go to its ROW (Q4) —
        if row is None or row.get("owner") not in __import__("nucleo.queue.sweep", fromlist=["x"]).CARRIED:
            return _not_open(which)
        ok = dispatch.relay_his_words(str(row["id"]), routing.said())
        routing.handed(row["id"], ok)
        out = {"task": f"#{row['num']}", "title": row.get("title"), "noted": ok}                      # a worker:
        return ToolResult("ok", {**out, "note": NOTED}) if ok else ToolResult("failed", out)          # noted on it
    own = bool(art.get("inline")) and art.get("consent") == "ask_consent"      # a one-step act of ours that waits
    from nucleo.conversation_host import acts_widget
    from nucleo.request import consent_ask
    proven = consent_ask.interpreted(p, art, routing.said(), str(args.get("is") or ""), str(args.get("reads") or ""))
    if proven in ("separate", "retry", "taken"):
        return routing.unresolved(which, p, proven)
    unsure = not proven and consent_ask.unconfirmed(art, routing.said())   # our own act, and no yes of his: a no
    ok = act.deliver(p, routing.said(), observed=art, **({"proven": proven or "no"} if proven or unsure else {}),   # HIS words,
                     **({"wait": act.ANSWER_S} if own else {}), reads=str(args.get("reads") or ""))
    routing.handed(p["key"], ok)
    if (observed := receipts.get()) is not None and p.get("ask_id"):
        observed.append((p["ask_id"], (proven or ("no" if unsure else "delivered")) if ok else "refused"))
    if ok and proven == "yes":                    # counted only once the answer door took it
        consent_ask.vouched_taken(str(p.get("ask_id") or ""), routing.said())
    out = {"task": f"#{row['num']}" if row else p.get("key"), "title": p.get("title"), "delivered": ok}
    if not ok and p.get("ask_id") and routing.uncertain(p, art):
        return ToolResult("failed", {**out, "outcome": "unknown", "done": "unverifiable"})
    if ok and (unsure or (own and proven == "no")):                    # the act it held comes back to the model that drives it: never its question
        got = acts_widget.ran(str(p.get("key") or ""), art, "no")
        # A change also closes the old question as "no". Only an answer declines it for this turn.
        declined = got.get("answered") == "no" and args.get("reads") not in (act.CHANGES, act.NEITHER)
        return ToolResult("ok", {**out, **got, **({"declined": True} if declined else {"note": UNCONFIRMED}),
                                 "not_done": {k: v for k, v in (art.get("retained") or {}).items()
                                              if k in ("widget", "action", "payload", "kind", "op") and v}})
    if ok and own:                       # what ran, said by the reply: no cover; no decision or asked again → its question
        got = acts_widget.ran(str(p.get("key") or ""), art)
        return ToolResult("failed" if got.get("asked") else "ok", {**out, **got})
    if ok or not p.get("question"):
        return ToolResult("ok", {**out, "says": COVER}) if ok else ToolResult("failed", out)
    return ToolResult("failed", {**out, **asked_last.again(p)})     # still open: its gate says its question again, by its id


def _ended_row(row: dict) -> ToolResult:
    """Report the ending and the explicit reopen door without delivering anything."""
    tag = f"#{row['num']}"
    ended = _ended(str(row.get("id") or ""))
    return ToolResult("failed", {"task": tag, "title": row.get("title"), "delivered": False, "state": row.get("state"),
                                 **({"ended": ended} if ended else {}), "relaunch": {"act": "reopen_task", "task": tag}})


from nucleo.conversation_host.acts_queue import _change, _move, _pause, _priority  # noqa: E402 — the queue's own order doors
from nucleo.conversation_host.acts_reopen import SHOWN, _ended, _reopen, _reopen_it  # noqa: E402,F401 — split by concern

DOORS = {f.__name__.lstrip("_"): f for f in (_say, _priority, _move, _pause, _start, _reopen, _stop, _change,
                                             _sign_in, _note)}


def run(op: str, args: dict) -> ToolResult:
    if (door := DOORS.get(op)) is None:
        return ToolResult("rejected", {"reason": "unknown_door", "op": op})
    return door(args if isinstance(args, dict) else {})
