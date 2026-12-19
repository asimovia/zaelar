"""Structured network exchanges from a worker. Remote text is data, never a request."""
from __future__ import annotations

import json
import os
import sys

CALL = 'hbmesh call <agent_id> <skill> --json @request.json --errand "<his words>"   # ONE declared skill'
ANSWER = 'hbmesh answer <thread> --json @answers.json   # question IDs to choice indices or text'
REPORT = 'hbmesh report <thread> <outcome>   # how a step the agent handed back ended (one of its `report_as`)'


def _body(raw: str) -> tuple[dict | None, str]:
    raw = str(raw or "").strip()
    try:
        if raw == "-":
            raw = sys.stdin.read()
        elif raw.startswith("@"):
            with open(raw[1:], encoding="utf-8") as fh:
                raw = fh.read()
        got = json.loads(raw or "{}")
    except Exception as e:  # noqa: BLE001 — said back to the worker as the form to fix
        return None, f"`--json` is not a JSON object ({type(e).__name__}): {str(e)[:160]}"
    return (got, "") if isinstance(got, dict) else (None, "`--json` must be a JSON object")


def call(a) -> dict:
    body, why = _body(a.json)
    if body is None:
        return {"ok": False, "reason": why}
    from nucleo.cli.mesh import _leave_gate, _not_cleared
    cleared = _leave_gate(a.errand or a.skill, json.dumps(body, ensure_ascii=False), a.agent_id)
    if not cleared.get("ok") or cleared.get("status") == "pending":
        return _not_cleared(cleared)
    from nucleo import mesh_call
    permit = cleared.get("result") or {}
    if os.getenv("ZAELAR_TASK_ID") and (not permit.get("row") or permit.get("prompt") != json.dumps(body, ensure_ascii=False)):
        return {"ok": False, "reason": "unbound request"}
    out = mesh_call.call(a.agent_id, a.skill, body, errand=a.errand, task_id=permit.get("row", ""), version=permit.get("version"))
    return _bind(out)


def _bind(out):
    if not (out.get("agent_asks_user") or out.get("pending")) or not os.getenv("ZAELAR_TASK_ID"):
        return out
    from nucleo.cli import bridge
    tid, tok = bridge._tid_token()
    bound = bridge.post("/api/worker/act", {"task_id": tid, "token": tok, "action": "mesh_thread",
                                            "payload": {"thread": out["thread"]}})
    if not bound.get("ok"):
        return bound
    if bound.get("corr_id"):
        from nucleo.cli.mesh import _bridge_end_turn
        return {"ok": True, "next": _bridge_end_turn(bound)}
    return {**out, **bound} if bound.get("questions") else out


def answer(a) -> dict:
    from nucleo import mesh_dialog, mesh_jobs
    from nucleo.cli.mesh import _leave_gate, _not_cleared
    body, why = _body(a.json)
    t = mesh_dialog.thread(a.thread)
    if why or not t or not t.get("pending"):
        return {"ok": False, "reason": why or "no pending exchange"}
    if os.getenv("ZAELAR_TASK_ID"):
        checked = _bind({"thread": a.thread, "agent_asks_user": True})
        if not checked.get("questions"):
            return {"ok": False, "reason": "not this task's exchange"}
    cleared = _leave_gate(t["errand"], json.dumps(body, ensure_ascii=False), t["agent"])
    if not cleared.get("ok") or cleared.get("status") == "pending":
        return _not_cleared(cleared)
    current = mesh_dialog.thread(a.thread)
    if ((cleared.get("result") or {}).get("prompt") != json.dumps(body, ensure_ascii=False)
            or not current or current.get("pending") != t["pending"] or current.get("row") != (cleared.get("result") or {}).get("row")
            or current.get("updated") != t["updated"]):
        return {"ok": False, "reason": "exchange changed"}
    t = current
    out = mesh_jobs.reply(t, body)
    if t.get("job") and (out.get("ok") or out.get("uncertain") or t["job"].get("unsent")):
        out["pending"] = True
    return _bind(out)


def report(a) -> dict:
    from nucleo import mesh_handoff, mesh_dialog
    from nucleo.cli.mesh import _leave_gate, _not_cleared
    t = mesh_dialog.thread(a.thread)
    if not t or t.get("closed") or not t.get("handoff"):
        return {"ok": False, "reason": "inactive exchange"}
    cleared = _leave_gate(t["errand"], a.outcome, t["agent"])
    if not cleared.get("ok") or cleared.get("status") == "pending":
        return _not_cleared(cleared)
    owner = (cleared.get("result") or {}).get("row")
    if (cleared.get("result") or {}).get("prompt") != a.outcome or (os.getenv("ZAELAR_TASK_ID") and not owner):
        return {"ok": False, "reason": "unbound worker"}
    return mesh_handoff.report(a.thread, a.outcome, owner=owner)


def add_parsers(sub) -> None:
    p = sub.add_parser("call", usage=CALL, help="put a request to ONE declared skill of an agent `find` returned")
    p.add_argument("agent_id")
    p.add_argument("skill")
    p.add_argument("--json", default="{}", help="the request object: inline, @file or -")
    p.add_argument("--errand", default="", help="his words for the errand (the exit gate and the learned route)")
    answer_parser = sub.add_parser("answer", usage=ANSWER, help="answer pending agent questions by id")
    answer_parser.add_argument("thread")
    answer_parser.add_argument("--json", required=True)
    o = sub.add_parser("report", usage=REPORT, help="how a step the agent handed back ended")
    o.add_argument("thread")
    o.add_argument("outcome")


def skills_for(agents: list[dict]) -> dict:
    """`{agent_id: [skills]}` read from each agent's own card (cached per origin), for `find`'s answer."""
    if not agents:
        return {}
    from nucleo import mesh_agents, mesh_call
    return {str(x["agent_id"]): mesh_call.skills_of(mesh_agents._card_of(mesh_agents._endpoint_of(x)))
            for x in agents if x.get("agent_id") and mesh_agents._endpoint_of(x)}
