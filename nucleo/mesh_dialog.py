"""A network agent's question, read by SHAPE (never status words; no agent is named here): options keep the agent's own indices and his answer is bound to the ONE declared field, so no value is inferred."""
from __future__ import annotations

import copy
import hashlib
import json
import secrets
import time
from nucleo import mesh_calls, runtime_ids
ID_PREFIXES = {"thr": "a message thread", "mt_": "legacy: a message thread"}  # its ids' kinds (runtime_ids)

_TEXT_MAX, _LABEL_MAX, _MAX_QUESTIONS, _MAX_CHOICES = 400, 160, 12, 12
_KV_THREAD = "mesh:thread:"
_THREAD_TTL_S = 14 * 24 * 3600
_RULE_CLASS, _RULE_CHANNEL = "errand.mesh_serve", "mesh"


# ── reading ───────────────────────────────────────────────────────────────────────────────────────────────
def _text(v, n: int) -> str:
    from nucleo import untrusted
    return untrusted.neutralize(" ".join(str(v or "").split())[:n])


def _choice(c) -> dict | None:
    """One declared option, or None when it is not one he can pick as it stands (it asks for a value of his)."""
    if not isinstance(c, dict) or c.get("needsValue") or None in (c.get("set") or {}).values():
        return None
    label = _text(c.get("label") or c.get("id"), _LABEL_MAX)
    return {"label": label, **{k: c[k] for k in ("set", "id", "value") if c.get(k) not in (None, "")}} if label else None


def _question(q, i: int) -> dict | None:
    if not isinstance(q, dict):
        return None
    text = _text(q.get("text") or q.get("ask"), _TEXT_MAX)
    if not text:
        return None
    raw = q.get("choices") or []
    choices = [c for c in (_choice(c) for c in (raw if isinstance(raw, list) else [])) if c][:_MAX_CHOICES]
    free = [c for c in raw if isinstance(c, dict) and c.get("needsValue")] if isinstance(raw, list) else []
    for n, c in enumerate(choices):
        c["n"] = n                                   # the index he picks is the index in what he was shown
    out = {"id": str(q.get("id") or q.get("field") or f"q{i + 1}").strip(), "text": text, "choices": choices}
    if len(free) == 1:
        fields = free[0].get("set") or {}
        if isinstance(fields, dict) and list(fields.values()) == [None]:
            out["input"] = next(iter(fields))
        elif not fields and q.get("field"):
            out["input"] = str(q["field"])
    if q.get("field"):
        out["field"] = str(q["field"])
    return out


def questions_in(data) -> list[dict]:
    """The questions an agent's answer puts to its user, normalised; [] when it puts none. Structural only."""
    if not isinstance(data, dict):
        return []
    for node in (data, data.get("result") if isinstance(data.get("result"), dict) else {}):
        qs = node.get("questions")
        if isinstance(qs, list) and qs:
            out = [q for q in (_question(q, i) for i, q in enumerate(qs)) if q]
            if out:
                return out[:_MAX_QUESTIONS]
    status = data.get("status") if isinstance(data.get("status"), dict) else {}
    if str(status.get("state") or "") == "input-required":            # the A2A task state, a protocol name
        parts = ((status.get("message") or {}).get("parts") or []) if isinstance(status.get("message"), dict) else []
        text = " ".join(_text(p.get("text"), _TEXT_MAX) for p in parts if isinstance(p, dict) and p.get("text"))
        return [{"id": "input", "text": text[:_TEXT_MAX] or "?", "choices": []}]
    return []


# ── answering ─────────────────────────────────────────────────────────────────────────────────────────────
def set_path(body: dict, dotted: str, value) -> None:
    """Write `value` at a dotted path of `body`, creating the objects on the way."""
    node, keys = body, [k for k in str(dotted or "").split(".") if k]
    for k in keys[:-1]:
        if not isinstance(node.get(k), dict):
            node[k] = {}
        node = node[k]
    if keys:
        node[keys[-1]] = value


def apply(body: dict, question: dict, n: int | None, words: str = "") -> tuple[dict | None, dict | None, str]:
    """His answer → `(new_body, job_answer, why_not)`: an option's index, or his words for the single declared input. Never a range inferred from one value: the agent would act on what he did not say."""
    if n is None and question.get("input") and words.strip():
        out = copy.deepcopy(body or {})
        set_path(out, question["input"], words.strip())
        return out, None, ""
    choices = question.get("choices") or []
    choice = choices[n] if choices and n is not None and 0 <= n < len(choices) else None
    if choices and choice is None:
        return None, None, f"question {question.get('id')} is answered by one of its options"
    if not choices and not str(words or "").strip():
        return None, None, f"question {question.get('id')} needs his words"
    if choice is not None and choice.get("set"):
        out = copy.deepcopy(body or {})
        for path, v in choice["set"].items():
            set_path(out, path, v)
        return out, None, ""
    if question.get("field"):
        out = copy.deepcopy(body or {})
        set_path(out, question["field"], choice.get("value", choice.get("id", choice["label"])) if choice else words)
        return out, None, ""
    if choice is not None:
        return None, {"id": question.get("id"), "choice": choice.get("id") or choice["label"]}, ""
    return None, {"id": question.get("id"), "value": words}, ""


# ── his standing answers (the personal layer: HIS rules rows, never the genome) ─────────────────────────────
def _rule_key(agent_id: str, skill_id: str, qid: str) -> str:
    return f"mesh.mandate:{agent_id}/{skill_id}/{qid}".lower()


def remember(agent_id: str, skill_id: str, question: dict, n: int) -> bool:
    """Keep the VALUES of the choice he picked (a `set`) as his standing answer for this agent, skill and question."""
    choices = question.get("choices") or []
    choice = choices[n] if 0 <= n < len(choices) else None
    if not choice or not choice.get("set"):
        return False
    import rules
    rules.add(rules.class_scope(_RULE_CLASS, _RULE_CHANNEL), "pref", _rule_key(agent_id, skill_id, question["id"]),
              {"set": dict(choice["set"])}, text=choice["label"][:_LABEL_MAX], source="user", origin="mesh")
    return True


def prefill(agent_id: str, skill_id: str, questions: list[dict], body: dict) -> tuple[dict, list[dict], list[str]]:
    """Answer from his standing answers every question whose options include EXACTLY the values he chose before →
    `(body, still_open, labels_applied)`. The agent's option is only used when its values are his."""
    import rules
    out, still, applied = copy.deepcopy(body or {}), [], []
    anchors = rules.path(cls=_RULE_CLASS, channel=_RULE_CHANNEL)
    for q in questions:
        kept = rules.value(anchors, _rule_key(agent_id, skill_id, q.get("id") or ""))
        mine = kept.get("set") if isinstance(kept, dict) else None
        choice = next((c for c in q.get("choices") or [] if mine and c.get("set") == mine), None)
        if choice is None:
            still.append(q)
            continue
        out, _j, _w = apply(out, q, choice["n"])
        applied.append(f"{q['id']}: {choice['label']}")
    return out, still, applied


# ── threads: one open exchange with one agent, ONE row each (`sys_kv mesh:thread:<id>`) ───────────────────────
def _key(tid: str) -> str:
    return _KV_THREAD + str(tid or "").strip()


def save(thread: dict) -> str:
    """Store (or update) ONE thread under its own key — two processes never rewrite each other's. Returns its id."""
    from memory import api as memory
    from nucleo.mesh_jobs import deadline
    thread["id"] = thread.get("id") or f"mt_{secrets.token_hex(5)}"
    if not thread.get("updated"):
        thread.setdefault("created", time.time())
    thread.setdefault("deadline", deadline(thread))
    key = _key(thread["id"])
    with memory.kv_edit(key) as values:
        prior = values.get(key)
        if prior and prior["updated"] != thread.get("updated"):
            raise ValueError("stale exchange")
        revision = max(time.time(), (prior or {}).get("updated", 0) + 0.000001)
        values[key] = dict(thread, updated=revision)
    thread["updated"] = revision
    return thread["id"]


def thread(tid: str) -> dict | None:
    """The thread `tid`, or None."""
    from memory import api as memory
    t = memory.kv_get(_key(tid), strict=True) if tid else None
    return dict(t) if isinstance(t, dict) else None


def all_threads() -> list[dict]:
    """Every live thread; one older than its TTL is deleted on the way."""
    from memory import api as memory
    out = []
    for k in memory.kv_keys(_KV_THREAD, strict=True):
        t = memory.kv_get(k, strict=True)
        if not isinstance(t, dict):
            continue
        if not t.get("closed") or t.get("notify") or time.time() - float(t.get("updated") or 0) < _THREAD_TTL_S:
            out.append(t)
        else:
            memory.kv_del(k)
    return out


def current(t, *, claim=False, expired_result=False):
    """Only the live row and the instruction revision that cleared this exchange can release data."""
    from nucleo.mesh_jobs import deadline
    if not expired_result and time.time() >= deadline(t):
        return False
    if not (uid := t.get("row")):
        return not t.get("owner_version")
    from nucleo.circuit import ledger
    from nucleo.workers import task_record, exit_claim
    store = ledger.store()
    prior = (store.artifact_read(uid, "mesh_thread") or {}) if claim else {}
    if claim and prior.get("id") and prior["id"] != t["id"]:
        old = thread(prior["id"])
        if not old or not old.get("closed") or old.get("notify") or (
                prior.get("remote_id") and not prior.get("evaluated") and old.get("owner_version") == t.get("owner_version")):
            return False
    with store.artifact_edit(uid, task_record.SAID_SLOT, "mesh_thread") as (row, slots):
        line = task_record.latest(slots.get(task_record.SAID_SLOT) or [])
        version = [line.get("seq", 0), line.get("plan", 0)]
        if exit_claim._blocked(None, row, line, t.get("owner_version", version), False, ()):
            return False
        if claim:
            if (slots.get("mesh_thread") or {}) != prior:
                return False
            if prior.get("id") != t["id"]:
                slots["mesh_thread"] = {"id": t["id"]}
        return "owner_version" not in t or (slots.get("mesh_thread") or {}).get("id") == t["id"]


def _identity(t):
    tail = "result" if t["job"].get("done") else sorted(q["id"] for q in t["pending"])
    key = [t["endpoint"], t["agent"], t["id"], t.get("owner_version"), tail]
    return hashlib.sha256(json.dumps(key).encode()).hexdigest()[:32]


def publish(t):
    """The thread is the outbox. Commit the payload and pending bit together."""
    began = time.monotonic()
    t.update(notify=True, remote_id=_identity(t), attempt=1)
    save(t)
    mesh_calls.receipt(t, "save", "pending", began)
    deliver(t)


def deliver(t, *, recover=False):
    began = time.monotonic()
    t.setdefault("remote_id", _identity(t))
    verdict = _tell(t, recover=recover)
    if verdict in ("stored", "evaluated", "superseded", "displaced"):
        t.update(notify=False, waking=runtime_ids.process_token() if verdict == "stored" else "")
        if verdict == "superseded":
            t.update(closed=True, pending=[], asking=None)
            t["job"]["orphan"] = True
        save(t)
    mesh_calls.receipt(t, "return", verdict, began)


def _tell(t, *, recover=False):
    """Receive once on the task row. A wake is a hint, never a worker acknowledgement."""
    from nucleo import mesh_jobs
    from nucleo.circuit import ledger
    from nucleo.workers import task_record, exit_claim
    from nucleo.cli import worker_api_resume
    from nucleo.dispatch.registry import unclosed_uids
    uid, key, boot = t["row"], t["remote_id"], runtime_ids.process_token()
    store, began = ledger.store(), time.monotonic()
    with store.artifact_edit(uid, "mesh_thread", task_record.SAID_SLOT) as (row, slots):
        link = slots.get("mesh_thread") or {}
        if link.get("id") != t["id"]:
            return "displaced" if link else "unbound"
        line = task_record.latest(slots.get(task_record.SAID_SLOT, []))
        version = t.get("owner_version", [line.get("seq", 0), line.get("plan", 0)])
        if reason := exit_claim._blocked(None, row, line, version, False, ()):
            return reason
        if not t["job"].get("done") and time.time() >= mesh_jobs.deadline(t):
            return "expired"
        if (thread(t["id"]) or {}).get("updated") != t["updated"]:
            return "stale"
        waiting = row.get("state") == "waiting" and row.get("waiting_for") == mesh_jobs.WAIT
        duplicate = link.get("remote_id") == key
        if duplicate and link.get("evaluated"):
            return "evaluated"
        running = row.get("state") == "running" and not row.get("owner")
        if not waiting and not duplicate and not (recover and running and uid not in unclosed_uids()):
            return "unbound"
        if duplicate and link.get("boot") == boot:
            return "receiving" if waiting else "stored"
        wake = waiting or running or (duplicate and row.get("owner") == "worker" and row.get("state") == "pending")
        t["attempt"] = 1 + (link.get("attempt", 0) if duplicate else 0)
        slots["mesh_thread"] = dict(id=t["id"], version=version, remote_id=key, boot=boot, attempt=t["attempt"])
    mesh_calls.receipt(t, "receive", "duplicate" if duplicate else "stored", began)
    if not wake or (not waiting and uid in unclosed_uids()):
        return "stored"
    try:
        if waiting and not ledger.claim_wait(row, mesh_jobs.WAIT):
            raise RuntimeError("wait changed")
        if not current({**t, "owner_version": version}, expired_result=t["job"].get("done")):
            raise RuntimeError("exchange changed")
        if not worker_api_resume.resume_soon(uid, worker_api_resume.remote_entry(t), src="remote_job"):
            raise RuntimeError("worker unavailable")
    except Exception:
        with store.artifact_edit(uid, "mesh_thread") as (_, slots):
            if (link := slots.get("mesh_thread", {})).get("remote_id") == key and link.get("boot") == boot:
                link.pop("boot")
        mesh_calls.receipt(t, "wake", "retry", began)
        raise
    mesh_calls.receipt(t, "wake", "requested", began)
    return "stored"
