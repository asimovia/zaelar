"""nucleo/mesh_call.py — put a structured request to ONE declared skill of a network agent, and carry the exchange.

`serve` asks an agent's FIRST skill (a booking came back as a search). Here the skill is named and DECLARED by the card,
and the answer may be a result, a question for him (`mesh_dialog`, asked by `mesh_jobs`), a job, or a step handed back
(`mesh_handoff`). No agent and no skill is named here.

  · Price per skill (its own `pricing`, else the card's; unknown is not free). Free → direct. Priced → only through a
    deployment's relay (`<egress>/p/mesh/<host><path>`, the account's credential) AND with a tariff row
    `agent/<agent>.<skill>`; otherwise refused before anything leaves. A `402` is never paid.
  · One order, one thread, one key: the same skill for the same task reuses its open thread and its key (never the
    body's or the card's); a new order after a closed one is a new thread, a new key.
  · One effect at a time: while a step of the task may have taken effect unseen (a KEYED send unanswered, an open job,
    a handed-back step unreported) no OTHER skill is called for it, and the refusal names the way out.
"""
from __future__ import annotations

import hashlib
import json
import urllib.parse
import time

from nucleo import mesh_calls, mesh_dialog as dialog

DIRECT, RELAY, REFUSED = "direct", "relay", "refused"
KEY_FIELD = "idempotency_key"
_PREFILL_ROUNDS = 2


# ── the card: one skill, its price ──────────────────────────────────────────────────────────────────────────
def skills_of(card: dict | None) -> list[dict]:
    """The card's skills for a worker's context: `[{id, name, free, describes}]`, in the card's order."""
    return [{"id": s["id"], "name": str(s.get("name") or "")[:80], "free": is_free(card, s["id"]),
             "describes": " ".join(str(s.get("description") or "").split())[:220]}
            for s in ((card or {}).get("skills") or []) if isinstance(s, dict) and str(s.get("id") or "").strip()]


def _skill(card: dict | None, skill_id: str) -> dict | None:
    return next((s for s in ((card or {}).get("skills") or []) if isinstance(s, dict) and skill_id
                 and str(s.get("id") or "").strip() == skill_id), None)


def is_free(card: dict | None, skill_id: str) -> bool:
    """True only when THIS skill's price is unambiguously zero — its own `pricing`, else the card's."""
    from nucleo.mesh_agents import _tier_is_free
    for pricing in ((_skill(card, skill_id) or {}).get("pricing"), (card or {}).get("pricing")):
        verdicts = [_tier_is_free(t) for t in (pricing if isinstance(pricing, list) else [pricing] if pricing else [])]
        if any(v is True for v in verdicts):
            return True
        if any(v is False for v in verdicts):
            return False
    return False


def tariff_key(agent_id: str, skill_id: str) -> str:
    return f"{agent_id}.{skill_id}".lower()


def route(agent_id: str, skill_id: str, free: bool) -> tuple[str, str]:
    """`(DIRECT|RELAY|REFUSED, why)` for one call of this skill (see the module docstring)."""
    from nucleo.energy import egress, tariffs
    if free:
        return DIRECT, ""
    if not (egress.mediated() and egress.credential()):
        return REFUSED, f"«{agent_id}» charges for «{skill_id}» and this engine only uses free skills — nothing was called"
    if not tariffs.has_rate("agent", tariff_key(agent_id, skill_id)):
        return REFUSED, f"«{agent_id}» charges for «{skill_id}» and this account cannot be charged for it — nothing was called"
    return RELAY, ""


def relay_url(endpoint: str, path: str) -> tuple[str, str]:
    """`(url, bearer)` of a relayed call: `<egress>/p/mesh/<host><path>` and this process's egress credential."""
    from nucleo.energy import egress
    return f"{egress.root()}/p/mesh/{urllib.parse.urlsplit(endpoint).netloc}{path}", egress.credential()


# ── one order ───────────────────────────────────────────────────────────────────────────────────────────────
def _unknown(t: dict) -> bool:
    """Has this thread a step that may have had an EFFECT nobody knows of? (a keyed send that got no answer · an open
    job · a handed-back step not reported). A send that carried no key is a read: its silence blocks nothing."""
    return ((t.get("last_status") == 0 and KEY_FIELD in (t.get("body") or {}))
            or bool((t.get("job") or {}).get("id") and not t["job"].get("done"))
            or bool(t.get("handoff") and not t["handoff"].get("outcome")))


def _threads_of(agent_id: str, task_id: str) -> list[dict]:
    return [t for t in dialog.all_threads() if task_id and (t.get("agent"), t.get("task_id")) == (agent_id, task_id)]


_WAIT_FOR = ("an earlier step of this order may have taken effect and nobody knows yet: {exit} — it is not tried "
             "again on another skill blindly")


def _agent(agent_id: str, errand: str) -> dict | None:
    """The agent the Oracle returns for this errand under that id — never one it does not (no catalogue)."""
    if not errand:
        return None
    from nucleo import mesh_agents
    return next((a for a in mesh_agents.find(errand).get("agents") or [] if str(a.get("agent_id")) == agent_id), None)


def call(agent_id: str, skill_id: str, body: dict, *, errand: str = "", task_id: str = "", version=None) -> dict:
    """Put `body` to skill `skill_id` of agent `agent_id`. Never raises; never pays."""
    agent = _agent(str(agent_id or "").strip(), errand)
    if not agent:
        return {"ok": False, "reason": f"«{agent_id}» is not an agent the network returns for this errand — pass his "
                                       "words as `--errand` and an agent_id `find` lists for them"}
    from nucleo import mesh_agents
    endpoint = mesh_agents._endpoint_of(agent)
    card = mesh_agents._card_of(endpoint) or {}
    if not _skill(card, skill_id):
        return {"ok": False, "agent": agent_id, "skills": skills_of(card),
                "reason": f"«{agent_id}» does not declare a skill «{skill_id}» — pick one of `skills`"}
    via, why = route(agent_id, skill_id, is_free(card, skill_id))
    if via == REFUSED:
        return {"ok": False, "agent": agent_id, "skill": skill_id, "priced": True, "reason": why}
    body = {k: v for k, v in (body or {}).items() if k != KEY_FIELD}          # the key is never the caller's
    mine = [] if body.get("dry_run") else _threads_of(agent_id, str(task_id or ""))
    if (other := next((t for t in mine if _unknown(t) and (t["skill"] != skill_id or t.get("handoff"))), None)):
        way = ("its job is followed on its own row" if other.get("job") else f"`hbmesh report {other['id']} …`"
               if other.get("handoff") else f"call «{other['skill']}» again with the same order to learn it")
        return {"ok": False, "agent": agent_id, "duplicate": True, "thread": other["id"],
                "reason": _WAIT_FOR.format(exit=way)}
    if via == RELAY:
        from nucleo.energy import lease_gate
        if not lease_gate.check("agent"):
            return {"ok": False, "agent": agent_id, "skill": skill_id, "reason": "no Energy left to start a priced call"}
    # A retry of the SAME skill for the same task reuses its open thread — and its key; a new order (that one closed)
    # is a new thread, a new key. The key is the thread's: never the body's, never the card's example.
    t = next((x for x in mine if x["skill"] == skill_id and not x.get("closed")), None) or {
        "agent": agent_id, "endpoint": endpoint, "skill": skill_id, "path": f"/v1/{skill_id}", "via": via,
        "task_id": str(task_id or ""), "timeout": mesh_agents.agent_timeout(agent)}
    if version is not None and not t.get("id"):
        for old in mine:
            if (old.get("owner_version") == version and old["skill"] == skill_id
                    and (old.get("result") is not None or (old.get("job") or {}).get("done"))
                    and old["endpoint"] == endpoint and old.get("order_body") == body):
                if old.get("notify") and old.get("job") and old.get("via") == via and dialog.current(old, expired_result=True):
                    return {"ok": True, "pending": True, "thread": old["id"], "job": old["job"]["id"], "next": _JOB_NEXT}
                return {"ok": False, "duplicate": True, "thread": old["id"], "reason": "result already stored"}
        t.update(row=task_id, owner_version=version, order_body=dict(body))
    if t.get("id"):
        prior = {k: v for k, v in t["body"].items() if k != KEY_FIELD}
        if (prior == body and t.get("job") and t.get("owner_version") == version and t["endpoint"] == endpoint
                and t["via"] == via and dialog.current(t)):
            return {"ok": True, "pending": True, "thread": t["id"], "job": t["job"]["id"], "next": _JOB_NEXT}
        if (prior != body or t["endpoint"] != endpoint or t["via"] != via or t.get("owner_version") != version
                or t.get("job") or t.get("pending") or (t.get("last_status") in (0, 202) and KEY_FIELD not in t["body"])):
            return {"ok": False, "duplicate": True, "thread": t["id"], "reason": "unresolved exchange"}
    keyed = KEY_FIELD in json.dumps((_skill(card, skill_id) or {}).get("examples") or [])
    if t.get("id") and (KEY_FIELD in t["body"]) != keyed:
        return {"ok": False, "duplicate": True, "reason": "changed request contract"}
    t.update(body=body, errand=str(errand or t.get("errand") or "")[:300])
    if not t.get("id"):
        dialog.save(t)
    if keyed:
        body[KEY_FIELD] = hashlib.sha256(f"order|{t['id']}".encode()).hexdigest()[:24]
    if version is not None and not dialog.current(t, claim=True):
        return {"ok": False, "reason": "inactive exchange"}
    return exchange(t)


def exchange(t: dict) -> dict:
    """Send the thread's request; answer from his standing answers what the agent asks in values he chose before (at
    most `_PREFILL_ROUNDS` times); return the outcome. The thread is saved either way."""
    applied: list[str] = []
    for _ in range(_PREFILL_ROUNDS + 1):
        began = time.monotonic()
        if not dialog.current(t):
            mesh_calls.receipt(t, "call", "inactive", began)
            return {"ok": False, "reason": "inactive exchange"}
        t["last_status"] = 0
        dialog.save(t)
        status, data = _send(t)
        mesh_calls.receipt(t, "call", "uncertain" if not status or status >= 500 or status == 408 else "ack" if status == 202 else
                           "response" if 200 <= status < 300 else "refused", began)
        questions = dialog.questions_in(data) if status and status < 500 and status != 408 else []
        if not questions:
            break
        body, still, used = dialog.prefill(t["agent"], t["skill"], questions, t["body"])
        if used:
            t["body"] = body
        if still or not used:
            questions = still
            break
        t["body"], applied = body, applied + used
    else:
        questions = []
    out = _outcome(t, status, data, questions)
    if applied:
        out["applied_his_standing_answers"] = applied
    dialog.save(t)
    return out


def _send(t: dict) -> tuple[int, dict | None]:
    from nucleo import mesh_agents
    to = relay_url(t["endpoint"], t["path"]) if t.get("via") == RELAY else None
    res = mesh_agents.ask({"agent_id": t["agent"], "endpoint": t["endpoint"], "exchange": t["id"]}, t["skill"], t["body"],
                          timeout=float(t.get("timeout") or 60), path=t["path"], to=to)
    t["last_status"] = int(res.get("status") or (402 if res.get("payment_required") else 0))
    return t["last_status"], res.get("data") if "data" in res else res.get("challenge")


def _outcome(t: dict, status: int, data, questions: list[dict]) -> dict:
    from nucleo import mesh_handoff
    base = {"agent": t["agent"], "skill": t["skill"], "thread": t["id"], "status": status}
    raw = data
    data = {k: v for k, v in data.items() if k not in ("jobToken", "token")} if isinstance(data, dict) else data
    t["closed"] = status != 0 and not (isinstance(data, dict) and (data.get("jobId") or data.get("job_id"))) \
        and status != 202 and not questions and mesh_handoff.of(data) is None
    if status == 0 or status >= 500 or status == 408:
        t.update(last_status=0, closed=False)
        return {**base, "ok": False, "uncertain": True, "reason": f"«{t['agent']}» did not answer: "
                + ("calling the SAME skill again for this order carries the same key, so it is not done twice"
                   if KEY_FIELD in t["body"] else "its outcome is unknown — do not repeat it; tell him")}
    if status == 402:
        return {**base, "ok": False, "payment_required": True, "reason": f"«{t['agent']}» charges for this: not paid"}
    if questions:
        t["pending"] = questions
        return {**base, "ok": False, "agent_asks_user": [q["text"] for q in questions]}
    # A job: a `202` that names one, or any 2xx naming a `jobId` — the agent answers a retry under the same key with the
    # SAME job (measured contract: `200`, `duplicate: true`), which is that job, never a result.
    if isinstance(data, dict) and (status == 202 or (200 <= status < 300 and (data.get("jobId") or data.get("job_id")))):
        from nucleo import mesh_jobs
        job = mesh_jobs.opened(t, raw)
        if job:
            return {**base, "ok": True, "pending": True, "job": job["id"], "thread": job["thread"], "next": _JOB_NEXT}
    if status == 202 or (200 <= status < 300 and (data is None or data == {} or
                                                 (isinstance(data, dict) and data.get("final") is False))):
        t.update(closed=False, last_status=202)
        return {**base, "ok": False, "uncertain": True, "reason": "acknowledged without a result"}
    if status == 409:
        return {**base, "ok": False, "conflict": True, "data": data,
                "reason": f"«{t['agent']}» refused to do it again or at all (see `data`): not retried"}
    if not 200 <= status < 300:
        from nucleo.mesh_agents import _what_the_agent_asks_for
        return {**base, "ok": False, "agent_asks": _what_the_agent_asks_for(data),
                "reason": f"«{t['agent']}» answered {status} (see `agent_asks`)"}
    from nucleo import routes as _routes
    plan = _routes.plan(t.get("errand") or "")          # a served skill teaches the playbook route (`plan`/`learn` never raise)
    if plan and plan.domain:
        _routes.learn(plan.domain, _routes.store.CH_MESH, target=f"{t['agent']}/{t['skill']}",
                      evidence=f"served «{str(t.get('errand') or '')[:60]}»", rank=10)
    if (handed := mesh_handoff.of(data)) is not None:
        mesh_handoff.keep(t, data)
        ask = mesh_handoff.open_question(handed)
        t["pending"] = [ask] if ask else []
        return {**base, "ok": True, "handed_back": handed, "your_order": t["body"], "next": mesh_handoff.NEXT,
                **({"agent_asks_user": [ask["text"]]} if ask else {})}
    from nucleo.mesh_jobs import _clip
    t["result"] = _clip(data)
    return {**base, "ok": True, "data": data}


_JOB_NEXT = ("End this turn. Your task resumes with questions or the outcome. Never claim completion yet.")
