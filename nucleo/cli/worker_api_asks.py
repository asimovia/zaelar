"""nucleo/cli/worker_api_asks.py — a worker's question is DURABLE: the row waits, the act it retains is an artefact.

V2-851 §3/§3a. A worker asks through the bridge → `_register_ask` writes the row (`state=waiting`,
`waiting_for=user_answer`, `ask_id`, `ask`) and the question with its retained act to the task's artefact slot
`ask`, then emits `worker.ask`; the bus sink below turns it into the observer's `ask` event (the question on screen).
The worker's process ends after asking; an answer resumes THAT task's session (`nucleo/cli/worker_api_resume`).

The RAM registry (`worker_api._ACTS`) is only a cache of the live session's questions; the truth is the row and its
artefact, so a restart loses nothing. Which waiting task an utterance answers is never decided here: a screen answer
carries its `ask_id`, a spoken one is routed by the switchboard (`nucleo/switchboard`); the answering
lives in `nucleo/cli/worker_api_answer`.
"""
from __future__ import annotations

import time

from nucleo.circuit.ledger import USER_ANSWER  # what a task waits for when it waits for his answer


def purge_task(task_id: str) -> int:
    """A dead session's PENDING cache entries are dropped (the durable question stays on its row). Called by dispatch."""
    n = 0
    for corr, e in list(_m._ACTS.items()):
        if e.get("task_id") == str(task_id) and e.get("state") == "pending":
            _m._ACTS.pop(corr, None)
            n += 1
    return n


def _prune() -> None:
    """Prune old ANSWERED entries so the registry never grows without limit."""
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
                  options: list | None = None, remote: dict | None = None, ask_id: str = "",
                  act_for: dict | None = None, decides: str = "") -> str:
    """Record a question (ask_user or an act's CONFIRM, §v3·K): the row WAITS, the retained act is an artefact, and
    `worker.ask` is emitted. The session is marked parked: its process ends and an answer resumes it by id. A
    question holds only the act it was asked for: a question of the worker's own holds none, whatever its row's
    question before it held — a yes to «shall I use the work number?» never runs a send asked about earlier."""
    _m._prune()
    corr = ask_id or _m._new_corr(rec.task_id, action)
    uid = str(getattr(rec, "uid", "") or "")
    opts = [str(o) for o in (options or []) if str(o or "").strip()]
    entry = {"corr_id": corr, "ask_id": corr, "task_id": str(rec.task_id), "uid": uid, "action": action,
             "question": question, "state": "pending", "answer": "", "result": None,
             "retained": retained or {},
             "options": opts, "session": str(getattr(rec, "native_sid", "") or ""), "created": time.time(),
             **({"remote": remote, "kind": "clarify"} if remote else {}),   # a network agent asks (`mesh_jobs`)
             **({"for": dict(act_for), "kind": "consent"} if act_for else {}),   # it asks for ONE act: his yes grants it
             **({"decides": decides} if decides else {})}   # the requirement his declared yes or no decides (INI-083 F1)
    _m._ACTS[corr] = entry
    rec.waiting_on = "user"
    rec.ask = question
    rec.ask_corr = corr
    try:
        rec.parked = True              # the session ends after asking; `_finish` parks it instead of closing
    except Exception as e:  # noqa: BLE001
        _note(e)
    from nucleo.circuit import asker
    got = asker.ask(uid, entry, bus_id=str(rec.task_id))
    if got and got != corr:            # the same question again: the open one stands, and its id is the answer's
        _m._ACTS.pop(corr, None)
        _m._ACTS.setdefault(got, {**entry, "corr_id": got, "ask_id": got})
        rec.ask_corr = corr = got
    return corr


# ── what waits (the rows are the truth) ────────────────────────────────────────────────────────────────────
def open_asks() -> list[dict]:
    """Every task that waits for his answer, oldest first: `{task_id (row id), ask_id, question, title, since}`."""
    out = []
    try:
        from nucleo.circuit import ledger
        _ts = ledger.store()
        rows = _ts.tasks_where(states=("waiting",), visible_only=False, limit=50, waiting_for=USER_ANSWER)
    except Exception:  # noqa: BLE001
        rows = []
    for r in rows:
        if str(r.get("waiting_for") or "") != USER_ANSWER or not r.get("ask_id"):
            continue
        art = _artefact(str(r.get("id") or ""))
        out.append({"task_id": str(r.get("id") or ""), "ask_id": str(r.get("ask_id") or ""),
                    "question": str(r.get("ask") or ""), "title": str(r.get("title") or r.get("goal") or ""),
                    "since": int(r.get("waiting_since") or 0), "trace": str(r.get("trace_id") or ""),
                    # an inline door's ASK_WHICH: the candidates his answer is one of (V2-851 §3a)
                    "candidates": [str(c) for c in (art.get("candidates") or [])], "said": bool(art.get("said"))})
    return out


def open_ask(uid: str) -> dict | None:
    """The question task `uid` waits on, or None when it waits on none."""
    return next((a for a in open_asks() if a["task_id"] == str(uid or "")), None)


def has_pending_ask() -> bool:
    return bool(open_asks()) or any(e["state"] == "pending" for e in _m._ACTS.values())


def pending_asks() -> list[dict]:
    """Open questions, oldest first, for the voice relay — never a routing (`nucleo/switchboard` routes). The rows
    are the truth: a cached question whose row no longer waits on it (his words already reached it) is not one to say."""
    from nucleo.circuit.asker import row_waits
    seen, out = set(), []
    for a in open_asks():
        seen.add(a["ask_id"])
        out.append({"corr_id": a["ask_id"], "ask_id": a["ask_id"], "task_id": a["task_id"], "said": a["said"],
                    "question": a["question"], "action": (_artefact(a["task_id"]).get("action") or "ask_user")})
    for e in sorted(_m._ACTS.values(), key=lambda e: e["created"]):
        if e["state"] == "pending" and e["corr_id"] not in seen and (not e.get("uid") or row_waits(e["uid"], e["corr_id"])):
            out.append({"corr_id": e["corr_id"], "ask_id": e["corr_id"], "task_id": e.get("uid") or e["task_id"],
                        "question": e["question"], "action": e["action"], "said": bool(e.get("said"))})
    return out


def ask_said(ask: dict) -> None:
    """The relay said this open question: the mark goes on its durable entry (`asker.said`) and on the live cache."""
    corr = str(ask.get("ask_id") or ask.get("corr_id") or "")
    _said(str(ask.get("task_id") or ""), corr)
    _m._ACTS.get(corr, {})["said"] = True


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
        if rec is not None:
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


from nucleo.cli import worker_api as _m  # noqa: E402 — last, so importing this module first still resolves
