"""The `Tools` port's TASK acts (INI-078 F2 step 3): his errands, carried to the doors that already run them.

Declared in `declared.json` (`acts`, door `task`), each to its one door — never rebuilt here:

  start      `acts.errand.escalate_to_slowbrain`, the ONE gateway every errand is born through (its refusals, its
             parking, a stopped agent, the capability gate: all the door's)
  reopen     `task_recall.voice_turn`: a finished errand and its sheet brought back, or a question which
  stop       `dispatch.cancel_soon` through the row's one cancel door, by its #n; a timed row by `later.stop`
  unschedule `pulse.scheduler.unschedule`, by its reference — said as it ended, found or not
  sign_in    `request.web_login.start` / `finish`: the real browser opened for HIM to sign in, and his «done»
  note       `support_note.spoken`: his report kept on the timeline and sent to the feedback list (the form's door)
  say        `switchboard.act.deliver`, the one door his words take to a process, unread: a waiting question's answer
             door, a running worker's next words — the process the model named by its number; an ENDED task is
             never relaunched by it (it answers how it ended and names `reopen`, INI-083 N17/N18)

What each returns is the door's own fact: the model says it. The model only points his words at a task: it never
reads them for it, and what they decide is that task's answer door and its worker's.
"""
from __future__ import annotations

from conversation.ports import COVER, ToolResult


def errand_context(args: dict) -> dict:
    """What the model's call decides about an errand, in the context its readers already respect (`request/kind`
    reads `kind_of` and `sure_order` off it): its kind, its consent class, the surface he will look at, the NAME of
    the declared action it starts with, and his words. The model's order IS the decision: carried at full confidence."""
    from nucleo.conversation_host import acts_life, routing, turns
    from nucleo.request import kind as _kind
    said = routing.said()
    ctx: dict = {"origin": "conversation", **({"heard": said, "said": said} if said else {})}
    if turns.run_in_course():     # its sibling calls of this run are other tasks, never a duplicate of this one
        ctx["run"] = turns.run_in_course()
    for arg, key in (("kind", _kind.KEY), ("class", "errand_class")):
        if str(args.get(arg) or "").strip():
            ctx[key] = {"choice": str(args[arg]).strip(), "confidence": 1.0}
    if str(args.get("surface") or "").strip():
        ctx["surface"] = str(args["surface"]).strip()
    wid, act = str(args.get("widget") or "").strip(), str(args.get("action") or "").strip()
    if wid and act and _worker_may(wid, act):
        # the declared action it starts with, by NAME: never its values — the worker composes them from his words (C16)
        ctx["first_act"] = {"widget": wid, "action": act}
    return acts_life.born_with(ctx, args)       # widget work is born with the widget it builds


def _worker_may(wid: str, act: str) -> bool:
    """A task's first act is one its worker may run: a card's act the bridge refuses a worker (the browser's clicks —
    that work is done by its own tools) is never named to it."""
    from nucleo.cli import worker_policy as wp
    return wp.classify_act("widget_data", {"widget_id": wid.split("::", 1)[0], "action": act, "payload": {}}) != wp.DENY


def direct_instead(args: dict) -> ToolResult | None:
    """C16's mirror (FD-0 P1): a `direct` action asked as a task is none — it comes back with its fields, to call now
    (`widget_action`), `ok`: never a refused act to apologise for. None = a task (no action, unknown, or WORK)."""
    from nucleo.conversation_host.acts_widget import _offered
    from widgets import actions as wactions
    from widgets import brief
    from widgets import read as widget_read
    named, action = str(args.get("widget") or "").strip(), str(args.get("action") or "").strip()
    wid = widget_read.resolve(named) if named and action else None
    offered = _offered(wid.split("::", 1)[0]) if wid else {}
    if action not in offered or not wactions.direct(offered[action], action, offered):
        return None
    return ToolResult("ok", {"runs_as": "direct", "no_task": True, "widget": wid.split("::", 1)[0], "action": action,
                             "call": "widget_action", "fields": brief._payload_keys({action: offered[action]})})


def _start(args: dict) -> ToolResult:
    from nucleo.acts import errand
    from nucleo.conversation_host import acts_life
    if not (request := str(args.get("request") or "").strip()):
        return ToolResult("failed", {"reason": "no_request"})
    if (amends := str(args.get("amends") or "").strip()):   # his words are THAT open row's order, by its doors, as a
        row = numbered(amends)                                # change; a parked start's takes this call's verdicts
        __import__("nucleo.dispatch.confirm", fromlist=["x"]).restate(str(row["id"]) if row else amends.lstrip("#"), errand_context(args))
        return _say_one(amends, {"text": request, "reads": "changes"})   # nothing new opens (INI-090 S2)
    if (direct := direct_instead(args) or acts_life.name_it(args)) is not None:     # …or widget work on a tie of his
        return direct
    from nucleo.dispatch import confirm
    ctx = errand_context(args)
    if (row := confirm.building(str(ctx.get("widget") or ""))):     # one row per widget: his words go to that row
        held = numbered(row)                                         # an ended build that holds its draft (N12): his
        if held is not None and held.get("state") in __import__("nucleo.queue", fromlist=["x"]).ARCHIVED:   # ORDER
            from nucleo.conversation_host import routing             # reopens it — an order, never a say (N17/N18)
            return _reopen_it(held, routing.said() or request)
        return _say_one(row, {"text": request})
    # our OFFER (`ask`, the model's words): parked, asked once, his yes starts it `offered`. Work HE did not ask for (the
    # bounded reader of his words, V2-950) is handed back to the model: no line of ours is said (INI-080 change 4).
    from nucleo.conversation_host import routing
    from nucleo.request import asked, consent_ask, kind as _kind
    ask = str(args.get("ask") or "").strip()
    from nucleo.switchboard import board
    if not ask and consent_ask.declared_answer(routing.said()) and any(p.get("question") for p in board.open_processes()):
        # a bare yes or no while a task waits on a question is that task's answer (`task_say`), never an order
        return ToolResult("ok", {"no_task": True, "why": "his words this turn are an answer, not an order: hand them "
                                 "to the open task they answer (task_say); nothing new is started"})
    if not ask and asked.read(routing.said(), "start_task") != asked.REQUESTED:
        return ToolResult("refused", {"reason": NOT_ASKED})
    if ask:
        ask_id = confirm.remember_offer(request, context=ctx, question=ask[:200])
        return ToolResult("ok", {"asked": ask[:200], "ask_id": ask_id, "says": "door", "waits_for": "his yes"}) \
            if ask_id else ToolResult("failed", {"reason": "no_row_to_ask_on"})
    # a class that asks before it starts (money: `errand.asks_first`) is asked HERE, as the line of this turn, tied to
    # its row — never «on it» now and a notice later that he may not hear (his first yes then found no question)
    cls = errand.class_of(ctx.get("errand_class"), request)
    if errand.asks_first(cls, confirmed=False, verdict=ctx.get("errand_class")):
        from nucleo import danger
        q = danger.confirm_question(request, cls=cls)
        ask_id = confirm.remember_offer(request, context=ctx, question=q, offered=False)
        return ToolResult("ok", {"asked": q, "ask_id": ask_id, "says": "door", "waits_for": "his yes"}) \
            if ask_id else ToolResult("failed", {"reason": "no_row_to_ask_on"})
    tid = errand.escalate_to_slowbrain(request, context={**ctx, _kind.SURE: True})
    if not tid:                                    # stopped (⏻): its door says so; the reply never says it is on it
        return ToolResult("rejected", {"reason": STOPPED if _stopped() else "the errand door did not start it"})
    num = __import__("nucleo.circuit.ledger", fromlist=["x"]).number_of(tid)    # THE number of the task, never `tid`
    return ToolResult("ok", {**({"task": f"#{num}"} if num else {}), "started": request[:160], "says": COVER})


def numbered(which) -> dict | None:
    """The task of the queue its `#n` (also `n`) or its row id names for good, open or ended (OPEN lists the ones ended
    a moment ago, TIMELINE the rest); None otherwise (S3: never a guess) — an errand's internal id never resolves."""
    from nucleo.circuit import ledger
    w = str(which or "").strip().lstrip("#")       # a number is its #n, anything else its uid: never one tried as the other
    row = (ledger.store().task_by_num(w) if w.isdigit() else ledger.store().task_get(w)) if w else None
    if row and __import__("nucleo.circuit.later", fromlist=["x"]).mine(row):   # a timed row (INI-090 S1): no lane
        return row
    return row if row and row.get("owner") and row.get("owner") != __import__("nucleo.queue", fromlist=["x"]).CONVERSATION else None


NOT_ASKED = "his words did not ask for this: nothing started or said — answer him, or offer it in your words with `ask`"
STOPPED = "the agent is stopped (⏻): it was NOT started — never say you are on it; it starts once he switches it on"
UNCONFIRMED = ("his words were not a yes to it: `not_done` did NOT run and its question is closed — do what his "
               "words ask now, with the act that does it; never ask that question again")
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
    from nucleo.conversation_host import routing
    which = str(args.get("task") or "").strip()
    if not which:
        return ToolResult("failed", {"reason": "which_task"})
    row = numbered(which)
    if row is None and which.lower() not in ("all", "*"):
        return _not_open(which)
    from nucleo.circuit import later
    if row is not None and later.mine(row):        # a timed row: its receipt is the row and its clock, read back
        got = later.stop(str(row["id"]))
        return ToolResult("ok", {"stopped": [got["task"]], "receipt": got}) if got["ok"] else \
            ToolResult("failed", {"reason": got.get("error") or "not_stopped", "receipt": got})
    if row is not None and not (key := _session_of(str(row["id"]))):   # nothing runs it: it leaves the queue now
        ok = __import__("nucleo.dispatch.control", fromlist=["x"]).cancel_row(str(row["id"])) == "cancelled"
        return ToolResult("ok" if ok else "failed", {"stopped": [f"#{row['num']}"]} if ok else {"reason": "refused"})
    tids = dispatch.cancel_soon(key if row is not None else which)
    __import__("nucleo.request.stop_row", fromlist=["x"]).stopped_by_his_turn(tids, words=routing.said())
    if not tids and row is None:                 # «all» with nothing running: a fact to say, never a failure
        return ToolResult("ok", {"stopped": [], "nothing_running": True})
    return ToolResult("ok" if tids else "failed", {"stopped": tids} if tids else {"reason": "no_such_task"})


def _unschedule(args: dict) -> ToolResult:
    from nucleo.pulse import scheduler
    r = scheduler.unschedule(str(args.get("job") or "").strip())
    if r.get("ok"):
        return ToolResult("ok", {"cancelled": r.get("label") or r.get("id")})
    return ToolResult("failed", {"reason": "no_such_job", **{k: v for k, v in r.items() if k != "ok"}})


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
    """A note for support (`support_note.spoken`): `note` is his whole request, `amends` the row of a report it sent that
    this one makes fuller (its choice). The receipt names the row written, which TIMELINE carries on (`_ended`)."""
    from nucleo.conversation_host import routing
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
    """His words to what open tasks DO — one by its `#n` (or a question's key OPEN lists), several (`#3 #5`), or `all`
    (every task waiting on a question): the same act with more than one destination, each handed over as he said them
    by the one delivery door (R-3). `is` is the model's reading of his answer to a question ITS OWN mouth asked (an
    inline row); a task a worker drives never takes it. Words that are not his yes to a one-step act of OURS close its
    question as not confirmed and the act comes back (`not_done`): the model that drives it reads them (INI-042 E1).
    Words a task's door refused come back with its open question and its answers."""
    import re
    from nucleo.switchboard import board
    asked = args.get("task")
    which = [str(w).strip() for w in (asked if isinstance(asked, list) else re.split(r"[\s,;]+", str(asked or ""))) if str(w).strip()]
    if [w.lower() for w in which] in (["all"], ["*"]):
        which = [str(p["key"]) for p in board.open_processes() if p.get("question")]
    got = [_say_one(w, args) for w in which] or [_not_open(str(asked or ""))]
    if len(got) == 1:
        return got[0]
    ok = [g for g in got if g.status == "ok" and "not_done" not in g.data]
    out = {"tasks": [g.data.get("task") for g in ok], "delivered": bool(ok),
           **({"not_taken": [g.data for g in got if g not in ok]} if len(ok) < len(got) else {})}
    return ToolResult("ok", {**out, **({"says": COVER} if len(ok) == len(got) else {})}) if ok else ToolResult("failed", out)


def _say_one(which: str, args: dict) -> ToolResult:
    from nucleo.conversation_host import routing
    from nucleo.switchboard import act, board
    row = numbered(which)
    if row is not None and row.get("state") in __import__("nucleo.queue", fromlist=["x"]).ARCHIVED:
        return _ended_row(row)            # words to an ENDED task relaunch nothing: only `reopen` does (INI-083 N17/N18)
    keys = {str(row["id"]), _session_of(str(row["id"]))} - {""} if row else {which.lstrip("#")}   # no row: only the [key]
    p = next((p for p in board.open_processes() if keys & {p.get("key"), *((p.get("dispatch"), p.get("ask_id")) if row else ())}), None)
    if args.get("again") in (True, "true"):     # its waiting question, said again by its door by its id (INI-083 H5c)
        if not (p and p.get("question")):
            return _not_open(which)
        return ToolResult("ok", {"task": f"#{row['num']}" if row else which, **_asked_last().again(p)})
    if p is None:                        # his yes already ran its act: the row follows its receipt, nothing to pass on
        if row is not None and row.get("phase") == __import__("nucleo.queue", fromlist=["x"]).FOLLOWING:
            return ToolResult("ok", {"task": f"#{row['num']}", "title": row.get("title"), "already_approved": True})
        from nucleo import dispatch      # an open task no process carries right now: his words go to its ROW (Q4) —
        if row is None or row.get("owner") not in __import__("nucleo.queue.sweep", fromlist=["x"]).CARRIED:
            return _not_open(which)
        ok = dispatch.relay_his_words(str(row["id"]), routing.said() or str(args.get("text") or ""))   # not yet to
        out = {"task": f"#{row['num']}", "title": row.get("title"), "noted": ok}                      # a worker:
        return ToolResult("ok", {**out, "note": NOTED}) if ok else ToolResult("failed", out)          # noted on it
    from nucleo.circuit import asker
    from nucleo.conversation_host import acts_widget
    art = asker.artefact(str(p.get("key") or "")) if p.get("ask_id") else {}
    own = bool(art.get("inline")) and art.get("consent") == "ask_consent"      # a one-step act of ours that waits
    from nucleo.request import consent_ask
    proven = consent_ask.vouched_yes(p, art, routing.said(), str(args.get("is") or ""), str(args.get("reads") or ""))
    unsure = not proven and consent_ask.unconfirmed(art, routing.said())   # our own act, and no yes of his: a no
    ok = act.deliver(p, routing.said(), **({"proven": proven or "no"} if proven or unsure else {}),   # HIS words,
                     **({"wait": act.ANSWER_S} if own else {}), reads=str(args.get("reads") or ""))
    if ok and proven:                    # counted only once the answer door took it
        consent_ask.vouched_taken(str(p.get("ask_id") or ""), routing.said())
    out = {"task": f"#{row['num']}" if row else p.get("key"), "title": p.get("title"), "delivered": ok}
    if ok and unsure:                    # the act it held comes back to the model that drives it: never its question
        return ToolResult("ok", {**out, **acts_widget.ran(str(p.get("key") or ""), art, "no"), "note": UNCONFIRMED,
                                 "not_done": {k: v for k, v in (art.get("retained") or {}).items()
                                              if k in ("widget", "action", "payload", "kind", "op") and v}})
    if ok and own:                       # what ran, said by the reply: no cover; no decision or asked again → its question
        got = acts_widget.ran(str(p.get("key") or ""), art)
        return ToolResult("failed" if got.get("asked") else "ok", {**out, **got})
    if ok or not p.get("question"):
        return ToolResult("ok", {**out, "says": COVER}) if ok else ToolResult("failed", out)
    return ToolResult("failed", {**out, **_asked_last().again(p)})     # still open: its gate says its question again, by its id



def _asked_last():
    from nucleo.circuit import asked_last
    return asked_last


def _ended_row(row: dict) -> ToolResult:
    """An ended task his words were handed to: nothing is delivered and nothing runs again. It answers as a find does —
    how it ended, from the row (`_ended`) — and names the one door that brings it back to work, as data."""
    tag = f"#{row['num']}"
    ended = _ended(str(row.get("id") or ""))
    return ToolResult("failed", {"task": tag, "title": row.get("title"), "delivered": False, "state": row.get("state"),
                                 **({"ended": ended} if ended else {}), "relaunch": {"act": "reopen_task", "task": tag}})


from nucleo.conversation_host.acts_queue import _change, _move, _pause, _priority  # noqa: E402 — the queue's own order doors
from nucleo.conversation_host.acts_reopen import SHOWN, _ended, _reopen, _reopen_it  # noqa: E402,F401 — split by concern

DOORS = {f.__name__.lstrip("_"): f for f in (_say, _priority, _move, _pause, _start, _reopen, _stop, _change,
                                             _unschedule, _sign_in, _note)}


def run(op: str, args: dict) -> ToolResult:
    door = DOORS.get(op)
    if door is None:
        return ToolResult("rejected", {"reason": "unknown_door", "op": op})
    return door(args if isinstance(args, dict) else {})
