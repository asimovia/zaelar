"""A worker's question is DURABLE: it lives on the row and its artefact, so a restart loses nothing and the worker's process may end after asking. The registry only caches live sessions."""
from __future__ import annotations

import time

from fastapi.responses import JSONResponse

from nucleo.circuit.ledger import USER_ANSWER  # what a task waits for when it waits for his answer


class _BridgeReply(JSONResponse):
    """The provider owns the HTTP client. Drain through ASGI send, including disconnects."""
    async def __call__(self, scope, receive, send):
        from nucleo.queue import handoff
        try:
            await super().__call__(scope, receive, send)
        finally:
            handoff.leave(self.carrier)


def purge_task(task_id: str) -> int:
    n = 0
    for corr, e in list(_m._ACTS.items()):
        if e.get("task_id") == str(task_id) and e.get("state") == "pending":
            _m._ACTS.pop(corr, None)
            n += 1
    return n


def _prune() -> None:
    cut = time.time() - _m._ANSWERED_TTL_S
    for corr, e in list(_m._ACTS.items()):
        if e.get("state") == "answered" and float(e.get("created") or 0) < cut:
            _m._ACTS.pop(corr, None)


# The durable half — artefact, the row's wait, the question on screen — is THE asker's, shared with the inline path.
from nucleo.circuit.asker import (  # noqa: E402,F401 — one asker for the worker and the inline door
    _note, artefact as _artefact, emit_ask, keep as _keep, said as _said,
)


def _held_undecided(uid: str) -> dict:
    """The act the row's last question retained, while he has not decided it: not refused, not confirmed, not run —
    what a task that comes back is shown (`circuit/reopen.on_words`). A reader only: no later question takes it."""
    prev = _artefact(uid)
    ran = isinstance(prev.get("result"), dict) and prev["result"].get("ok")
    held = prev.get("retained") or {}
    return held if held.get("action") and not (prev.get("inline") or prev.get("declined") or prev.get("confirmed")
                                               or ran) else {}


def _register_ask(rec, question: str, action: str = "ask_user", retained: dict | None = None,
                  options: list | None = None, ask_id: str = "", requested: str = "",
                  act_for: dict | None = None, decides: str = "", source: tuple | None = None, sign_in: str = "") -> str:
    """Record a question (ask_user or an act's CONFIRM, §v3·K): the row WAITS, the retained act is an artefact, and
    `worker.ask` is emitted. The session is marked parked: its process ends and an answer resumes it by id. A
    question holds only the act it was asked for: a question of the worker's own holds none, whatever its row's
    question before it held — a yes to «shall I use the work number?» never runs a send asked about earlier."""
    from nucleo.circuit import asker
    if not retained and not act_for and not decides and getattr(rec, "uid", ""):
        repeats = sum(a["question"].strip() == question.strip() for a in asker.answered(rec.uid).values())
        if repeats >= 2:
            return ""
    _m._prune()
    corr = ask_id or _m._new_corr(rec.task_id, action)
    uid = str(getattr(rec, "uid", "") or "")
    opts = [str(o) for o in (options or []) if str(o or "").strip()]
    entry = {"corr_id": corr, "ask_id": corr, "task_id": str(rec.task_id), "uid": uid, "action": action,
             "question": question, "state": "pending", "answer": "", "result": None,
             "retained": retained or {}, **({"nav_task": sign_in, "sign_in": True} if sign_in else {}),
             "options": opts, "session": str(getattr(rec, "native_sid", "") or ""), "created": time.time(),
             **({"for": dict(act_for), "kind": "consent"} if act_for else {}),   # it asks for ONE act: his yes grants it
             **({"decides": decides} if decides else {})}   # the requirement his declared yes or no decides (INI-083 F1)
    if retained:
        from nucleo.workers import exit_claim
        entry["plan"] = exit_claim.version(uid)[1]
        from nucleo.workers import exit_review
        if proof := exit_review.clock_question(uid):
            entry["origin_ask"] = proof
        if requested:
            entry["requested"] = requested
    from nucleo.queue import handoff
    try:
        point = handoff.question_point(rec)
    except Exception as exc:
        _note(exc)
        return ""
    got = asker.ask(uid, entry, bus_id=str(rec.task_id), **({"source": source} if source else {}),
                    **({"checkpoint": point} if point else {}))
    if not got:
        return ""
    corr = got
    _m._ACTS[corr] = _artefact(uid) if uid else entry
    rec.waiting_on = "user"
    rec.ask = question
    rec.ask_corr = corr
    rec.parked = True
    handoff.question_waits(rec, corr)
    return corr


# ── what waits (the rows are the truth) ────────────────────────────────────────────────────────────────────
def open_asks(*, ask_id: str = "") -> list[dict]:
    """Every task that waits for his answer, oldest first: `{task_id (row id), ask_id, question, title, since}`."""
    out = []
    try:
        from nucleo.circuit import ledger
        _ts = ledger.store()
        rows = _ts.tasks_where(states=("waiting",), visible_only=False, limit=50, waiting_for=USER_ANSWER, **({"ask_id": ask_id} if ask_id else {}))
    except Exception:  # noqa: BLE001
        rows = []
    for r in rows:
        if str(r.get("waiting_for") or "") != USER_ANSWER or not r.get("ask_id"):
            continue
        art = _artefact(str(r.get("id") or ""))
        # Words and creation clock belong to the same generation.
        question = str((art.get("question") if art else r.get("ask")) or "")
        if art and (art.get("ask_id") != r["ask_id"] or not question):
            continue
        if art and __import__("nucleo.pulse.notice_ask", fromlist=["x"]).outlived(str(r.get("id") or ""), art):
            continue                         # nothing would receive his answer: closed, never read as open
        out.append({"task_id": str(r.get("id") or ""), "ask_id": str(r["ask_id"]),
                    "question": question, "title": str(r.get("title") or r.get("goal") or ""),
                    "since": int(r.get("waiting_since") or 0), "trace": str(r.get("trace_id") or ""), "gen": art.get("gen"),
                    "created": art.get("created"), "action": art.get("action") or "ask_user",
                    "told_at": art.get("told_at"), "reminder": art.get("reminder") or {},
                    "candidates": [str(c) for c in (art.get("candidates") or [])], "said": bool(art.get("said"))})
    return out


def open_ask(uid: str) -> dict | None:
    """The question task `uid` waits on, or None when it waits on none."""
    return next((a for a in open_asks() if a["task_id"] == str(uid or "")), None)


def screen_pick(uid, ask_id, text):
    """Match the button and row from one still-open generation. Never choose between duplicate labels."""
    a = next((r for r in open_asks(ask_id=ask_id) if r["task_id"] == uid), None)
    if a is None or a["ask_id"] != str(ask_id or ""):
        return None
    entry = _artefact(uid)
    if entry.get("ask_id") != ask_id or not entry.get("gen") or entry["gen"] != a.get("gen") or entry.get("state") != "pending":
        return None
    opts = [str(o) for o in (entry.get("options") or [])]
    if opts.count(str(text)) > 1:
        return None
    choice = opts.index(str(text)) if str(text) in opts else None
    return entry, choice


def has_pending_ask() -> bool:
    return bool(open_asks())


def pending_asks() -> list[dict]:
    """Relay one consistent snapshot, including the identity checked after wording."""
    return [dict(a, corr_id=a["ask_id"]) for a in open_asks()]


def ask_said(ask: dict) -> None:
    uid, aid = ask["task_id"], ask["ask_id"]
    entry = _artefact(uid)
    if entry and entry.get("gen") == ask.get("relay_gen") and _said(uid, aid, entry=entry):
        cached = _m._ACTS.get(aid) or {}
        if cached.get("gen") == entry.get("gen") and cached.get("uid") == uid:
            cached["said"] = True


def _clear_waiting(task_id: str, corr_id: str) -> None:
    try:
        from nucleo import dispatch
        rec = dispatch.get_record(task_id)
        if rec is not None and getattr(rec, "ask_corr", "") == corr_id:
            rec.waiting_on = ""
            rec.ask = ""
            rec.ask_corr = ""
    except Exception as e:  # noqa: BLE001
        _note(e)


def _record_for(entry: dict):
    """The live record of the asking session, or a stand-in built from its row (the process ended after asking)."""
    try:
        from nucleo import dispatch
        rec = dispatch.get_record(entry.get("task_id"))
        if rec is not None and (not entry.get("uid") or getattr(rec, "uid", "") == entry["uid"]):
            return rec
    except Exception as e:  # noqa: BLE001
        _note(e)
    from types import SimpleNamespace
    row = {}
    try:
        from nucleo.circuit import ledger
        _ts = ledger.store()
        row = _ts.task_get(entry.get("uid") or "") or {}
    except Exception as e:  # noqa: BLE001
        _note(e)
    return SimpleNamespace(task_id=str(entry.get("task_id") or ""), uid=str(entry.get("uid") or ""),
                           trace_id=str(row.get("trace_id") or ""), surface=str(row.get("surface") or ""),
                           sheet=str(row.get("sheet") or ""), started=float(row.get("started_at") or 0),
                           depth=0, parent_task_id="", kind=str(row.get("kind") or "generic"), goal=str(row.get("goal") or ""))   # checkpoint 1 is read from the row and its spec


def _answered(corr_id: str, e: dict) -> bool:
    """His answer to `corr_id` was won and taken: only now does this process's index of questions hold it."""
    if corr_id in _m._ACTS:
        _m._ACTS[corr_id] = e
    return True


from nucleo.cli import worker_api as _m  # noqa: E402 — last, so importing this module first still resolves
