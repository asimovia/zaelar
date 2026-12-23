"""OPEN shows tasks, questions and outcomes. Only a presentation binds an implicit answer."""
from __future__ import annotations

import time

#: the most lines the block takes; past it, the rest is counted («… and N more pending»)
MAX_LINES = 12


def _age(since: int | float | None, now: float) -> str:
    s = max(0, int(now - float(since or now)))
    return f"{s} s ago" if s < 90 else f"{s // 60} min ago" if s < 5400 else f"{s // 3600} h ago"


def _answers(row: dict, targets=None) -> str:
    try:
        from nucleo.circuit import asker
        art = asker.artefact(str(row.get("id") or "")) or {}
        if (targets is not None and row.get("ask_id") == art.get("ask_id") and art.get("gen")
                and art.get("state") == "pending" and not art.get("inline")):
            targets[str(row["num"])] = (art["ask_id"], art["gen"])
        opts = art.get("options") or []
        return " / ".join(str(o.get("label") if isinstance(o, dict) else o) for o in opts if o)
    except Exception as e:  # noqa: BLE001 — a question with no declared answers is still listed
        __import__("loguru").logger.debug(f"open_block: the answers of {row.get('id')} unread ({e!r})")
        return ""


def _live() -> dict:
    try:
        from nucleo import dispatch
        return {str(s["uid"]): s for s in dispatch.active_sessions() if s.get("uid")}
    except Exception as e:  # noqa: BLE001 — the row's own progress still lists
        __import__("loguru").logger.debug(f"open_block: the live sessions unread ({e!r})")
        return {}


def line(row: dict, now: float, place: int = 0, live: dict | None = None, targets=None) -> str:
    """Render a queue row. Progress is never evidence of completion."""
    bits = [f"#{row.get('num')}", str(row.get("owner") or ""), str(row.get("state") or ""),
            " ".join(str(row.get("title") or row.get("goal") or "").split())[:140]]
    prog = {**(row.get("progress") or {}), **{k: v for k, v in (live or {}).items() if k in ("done", "total", "note")}}
    if (held := (live or {}).get("held")):     # V2-968 C8: the gate holds it — the next reply says it NOT started
        bits.append(f"NOT started, held {int(live.get('held_s') or 0)} s: {live.get('phase') or held}"[:140])
    if row.get("state") == "running" and not held:
        if prog.get("total"):
            bits.append(f"step {min(int(prog.get('done') or 0), int(prog['total']))}/{prog['total']}")
        if (phase := (live or {}).get("phase") or row.get("phase")):
            bits.append(str(phase)[:100])
        if (note := " ".join(str(prog.get("note") or "").split())):
            bits.append(f"NOT finished; its last progress note: «{note[:160]}»")   # a note, never its delivery
    elif row.get("state") == "waiting" and row.get("ask"):
        qid = f" as question {row['ask_id']}" if row.get("ask_id") else ""      # the id our line in TIMELINE carries
        last = " SAID LAST (his words naming no task go here only, never to the others)" if row.get("ask_id") and __import__("nucleo.circuit.asked_last", fromlist=["x"]).told_last(
            row["ask_id"]) is True else ""                                       # the one his unnamed words answer
        asked = f"ASKED{qid}{last} ({_age(row.get('waiting_since'), now)}): «{' '.join(str(row['ask']).split())[:240]}»"
        bits.append(asked + (f" · answers: {a}" if (a := _answers(row, targets)) else ""))
    elif __import__("nucleo.workers.ended", fromlist=["x"]).paused(row):   # his pause: no question, nothing to answer
        bits.append("PAUSED by him: only his «go on» (task_pause, go_on) resumes it")
    elif row.get("state") == "pending" and place:
        bits.append(f"{place}{('st', 'nd', 'rd')[place - 1] if place < 4 else 'th'} in line")
    return " · ".join(b for b in [*bits, _installed(row)] if b)


def _installed(row: dict) -> str:
    """What the install door put in his catalog for this task (a widget's build), from its receipt on the row: said
    whatever the task's state — a build stopped or failed after an install leaves that cut installed."""
    from nucleo.cli.worker_api_widget import installed_by
    got = installed_by(str(row.get("id") or ""))
    return f"INSTALLED by it: widget «{got['widget']}» is in his catalog, as its last install left it" if got.get("widget") else ""


def ended(row: dict, now: float) -> str:
    """A task archived a moment ago, as the model reads it: its number, how it ended, when, what it did. A FAILED one
    says what failed and with whom (its title) and never its raw reason — a status, a request or JSON read as «that
    cannot be done» (2026-11-21: «/group → 500 bad-request» in OPEN made the model refuse every group for an hour);
    the reason stays on its event. One whose end state does not hold says `unfinished` (`workers.ended`)."""
    from nucleo.workers import ended as _ended
    return " · ".join(b for b in [f"#{row.get('num')}", str(row.get("owner") or ""),
                                  f"ended {_ended.archived_end(row)} ({_age(row.get('finished_at'), now)})", did(row)] if b)


def _cut(text: str, n: int) -> str:
    return text if len(text) <= n else f"{text[:n]}…+{len(text) - n}"


def not_done(row: dict) -> str:
    """What an ended task did NOT get done, read off its kept ending (`circuit.ENDING`): who ended it, why (its code's
    one line, `verdict.REASONS`) and each clause of its end state that does not hold, with what was observed. A done
    row that kept a reason says only why. "" when it keeps none (a row from before the slot: its outcome speaks)."""
    from nucleo import circuit
    from nucleo.circuit import verdict, verify
    end = circuit.ending_of(str(row.get("id") or ""))
    why = verdict.REASONS.get(str(end.get("why") or ""), "")
    v = verdict.of(end.get("verdict"))
    if not end or (v is verdict.MET if v is not None else end.get("state") == "done"):
        return f"why: {why}" if why else ""
    head = "; ".join(x for x in (", ".join(f"{k} {end[k]}" for k in ("verdict", "by") if end.get(k)), why) if x)
    said = verify.said(end.get("clauses") or [])
    return f"NOT DONE ({head})" + (": " + "; ".join(said) if said else "")


def did(row: dict) -> str:
    """What an ended task did — its title, its result as its writer said it (never a failed row's raw reason) and, failed
    ones too, what it did NOT get done (`not_done`): the part OPEN and TIMELINE share. A long result is cut here, where
    it is read, saying so. A row that holds a receipt says its sentence, with its numbers, whatever its state: the ONE
    source of what it did (`spoken_delivery.told`, INI-083 N9)."""
    from nucleo.workers.spoken_delivery import told
    bits = [" ".join(str(row.get("title") or row.get("goal") or "").split())[:140]]
    said = told(str(row.get("id") or ""))
    if (out := said or (" ".join(str(row.get("outcome") or "").split()) if row.get("state") != "failed" else "")):
        bits.append(f"«{_cut(out, 240)}»")
    return " · ".join(b for b in [*bits, not_done(row), _installed(row)] if b)


def _other_questions(numbered: set) -> tuple[list[str], list]:
    """Questions open on something that is not a task of the queue (an act waiting for his yes), by their key."""
    out = []
    try:
        from nucleo.switchboard import board
        questions = [p for p in board.open_processes() if p.get('question')]
        for p in questions:
            if str(p.get("key") or "") not in numbered:
                out.append(f"[{p['key']}] · question · {str(p.get('title') or '')[:120]} · ASKED: «"
                           f"{str(p['question'])[:240]}»")
    except Exception as e:  # noqa: BLE001 — the queue's own tasks still list
        __import__("loguru").logger.debug(f"open_block: the other questions unread ({e!r})")
        return [], []
    return out, [(p.get('ask_id'), p.get('gen')) for p in questions]


def _timed() -> list[tuple[dict, str]]:
    """Include the current clocks even when no screen shows them."""
    try:
        from nucleo.circuit import later
        return [(r, later.line(r)) for r in later.live()]
    except Exception as e:  # noqa: BLE001 — the queue's own tasks still list
        __import__("loguru").logger.debug(f"open_block: the timed rows unread ({e!r})")
        return []


def _asked_last(now: float) -> str:
    from nucleo.conversation_host import route
    text, at = route.asked_once()
    return f"YOU ASKED HIM LAST ({_age(at, now)}): «{text.rstrip()[:240]}»" if text else ""


def text(now: float | None = None) -> str:
    from nucleo import queue
    now = time.time() if now is None else now
    view, live = queue.view(), _live()
    pending_left = 0
    from conversation.manager.before_model import observation
    LANES = [o for o in queue.OWNERS if o != queue.CONVERSATION]
    rows = [r for lane in LANES for r in view[lane]["running"] + view[lane]["waiting"]]
    targets = {}
    lines = [line(r, now, live=live.get(str(r.get("id") or "")), targets=targets) for r in rows[:MAX_LINES]]
    for lane in LANES:
        for i, r in enumerate(view[lane]["pending"], 1):
            if len(lines) < MAX_LINES:
                lines.append(line(r, now, place=i, live=live.get(str(r.get("id") or ""))))
            else:
                pending_left += 1
    timed = _timed()
    lines += [t for _r, t in timed][:max(0, MAX_LINES - len(lines))]
    numbered = {str(r.get("id") or "") for lane in queue.OWNERS for st in view[lane].values() for r in st}
    numbered |= {str(r.get("id") or "") for r, _t in timed}
    extra, observed = _other_questions(numbered)
    if (state := observation.get()) is not None:
        visible = {k: (targets[k], t) for r, t in zip(rows, lines) if (k := str(r.get("num"))) in targets and targets[k] in observed}
        unique = not extra and observed == list(targets.values()) and len(targets) == sum(bool(r.get("ask")) for r in rows) == 1
        state["revisions"], state["data_targets"] = visible if unique else {}, visible
    lines += extra[:max(0, MAX_LINES - len(lines))]
    if pending_left:
        lines.append(f"… and {pending_left} more pending")
    lines += [ended(r, now) for r in queue.recent(now)][:max(0, MAX_LINES - len(lines))]
    if asked := _asked_last(now):
        lines.append(asked)
    return "\n".join(lines)
