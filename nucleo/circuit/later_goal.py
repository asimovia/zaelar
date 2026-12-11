"""nucleo/circuit/later_goal.py — one run of a `goal` timed row, in the form its first run chose (INI-090 S1 F2, F3).

A `goal` row is fresh work at each of its times (read a price, search, check something). Its first run is a worker on
the `scheduled_run` playbook (a child of the row, one at a time; its first run at creation when it repeats), and that
worker records the row's FORM through one door (`choose_form`):
  · `recipe` — every datum comes from a DECLARED widget action that reads (never one that leaves): each later fire calls
    those steps through the worker's own act door, fills the sentence's `{slots}` from what they returned and says it,
    with no model. Data, never code. A fire whose verdict fails (an act refused or failed, a slot empty) falls back, in
    the same fire, to a worker with the failure in its brief; two failures in a row turn the row to `worker`;
  · `worker` — each fire is a fresh worker (judgement each time). Keep-warm is a cache of it: when the cadence falls
    inside `KEEP_WARM_S`, the run resumes the last run's session (its provider session id); with none, a fresh one.
A run that cannot start is said to him with the reason, never silence.
"""
from __future__ import annotations

from loguru import logger

from nucleo.circuit import later as _l
from nucleo.circuit import later_fire as _f

RECIPE, WORKER = "recipe", "worker"
#: A recipe's bounds: a few declared reads, the keys of a step, and how many failed fires in a row turn it to a worker.
MAX_STEPS, STEP_KEYS, FAILS_TO_WORKER = 3, ("widget", "action", "payload"), 2
#: Keep-warm: a cadence this short reuses the last run's worker session (the provider's prompt cache still holds it).
KEEP_WARM_S = 600


async def goal_on_his_yes(uid: str) -> dict:
    """His yes to a missed `goal` row (`needs_you` retained `later.GOAL_RUN`): its worker starts as it would have on
    time — the same fire, once, on the row his question waited on."""
    import time
    ts = _f._ts()
    row, art = ts.task_get(uid) or {}, ts.artifact_get(uid, _l.SLOT) or {}
    if art.get("does") != "goal" or str(row.get("state") or "") in ts.DONE_STATES:
        return {"ok": False, "error": "not a goal waiting for him"}
    if not ts.task_claim(uid, "waiting", "running"):
        return {"ok": False, "error": "taken"}               # his yes said twice: the worker starts once
    return await _f._fire_goal(uid, row, art, time.time())


def run_goal(uid: str, row: dict, art: dict, now: float, *, first: bool = False, failed: str = "",
             form: str = WORKER) -> dict:
    """One run of a `goal` row (INI-090 S1 F2): single-flight — while the worker of its last run is still alive this
    run is SKIPPED and counted, never a second worker; else a worker on the `scheduled_run` playbook, a child of the
    row. A worker that cannot start is said to him with the reason (one notice), never silence. `first`: the run at
    its creation, which takes no clock and moves no state."""
    from nucleo.circuit import ledger
    prev = str((art.get("runs") or {}).get("worker") or "")
    if prev and str((_f._ts().task_get(prev) or {}).get("state") or "") not in (*_f._ts().DONE_STATES, ""):
        return _f.rest(uid, row, art, now, ok=False, result="", why="skipped_running", first=first, pending=True,
                       runs={"skipped": int((art.get("runs") or {}).get("skipped") or 0) + 1})
    tid = _brief_worker(uid, row, art, failed)
    if not tid:
        _f._push(uid, _l._say().later_goal_not_run.format(what=str(row.get("title") or ""),
                                                       why=failed or _l._say().later_why_not_started))
    return _f.rest(uid, row, art, now, ok=bool(tid), result="" if tid else _l._say().later_why_not_started,
                   why="" if tid else "worker_not_started", first=first, pending=bool(tid),
                   runs={"worker": ledger.task_uid(tid)} if tid else {}, form=form, fallback=failed or None)


def ended(wuid: str) -> None:
    """`task.ended` of a run's worker: its verdict and summary written on its row (`runs.last_ok`, `last_result`,
    the brief's «last: …» next time), and a one-off `goal` row closes now, with that outcome — not when it started.
    Only the row's CURRENT run writes (`runs.worker`); any other ending is not a run of a timed row."""
    w = _f._ts().task_get(wuid) or {}
    uid = str(w.get("parent_id") or "")
    if not uid.startswith(_l.PREFIX):
        return
    art = _f._ts().artifact_get(uid, _l.SLOT) or {}
    runs = dict(art.get("runs") or {})
    if art.get("does") != "goal" or str(runs.get("worker") or "") != wuid:
        return
    from nucleo.circuit import verdict as _v
    ok = str(w.get("state") or "") == "done" and str(w.get("verdict") or "") not in (_v.UNMET.name, _v.CANNOT.name)
    said = str(w.get("outcome") or "")[:240]
    runs.update(last_ok=ok, last_result=said, last_verdict=str(w.get("verdict") or w.get("state") or ""))
    _f._ts().artifact_put(uid, _l.SLOT, {**art, "runs": runs})
    row = _f._ts().task_get(uid) or {}
    _l._event("⏰ a scheduled run ended", f"{row.get('title') or ''} · {said[:120]}", uid, ok=ok, form="worker",
              worker=wuid, verdict=runs["last_verdict"], fire=int(runs.get("fire_count") or 0))
    if row.get("mode") != "recurring" and str(row.get("state") or "") == "running":
        from nucleo import circuit
        circuit.settle(row=uid, state="done" if ok else "failed", outcome=said)


def _brief_worker(uid: str, row: dict, art: dict, failed: str = "") -> int:
    """Start the run's worker: its request is the row's goal, its brief names the run (which, how often, the last
    result, the recipe's failure it falls back from), its playbook is `scheduled_run` and its parent is the row; warm
    (`_warm`) when the cadence allows. The worker's task id, 0 if refused."""
    from nucleo.acts import errand
    from nucleo.workers.prompts import playbook
    runs = art.get("runs") or {}
    goal = str(art.get("goal") or row.get("goal") or row.get("title") or "")
    run = (f"[SCHEDULED RUN {int(runs.get('fire_count') or 0) + 1} · {art.get('display') or art.get('when') or ''}"
           f"{' · last: ' + str(runs.get('last_result'))[:200] if runs.get('last_result') else ''}"
           f"{' · its recipe failed: ' + failed[:200] + ' — repair it or choose worker' if failed else ''}"
           f"{' · no form yet: choose it' if not art.get('form') else ''}]")
    ctx = {"src": "scheduled", "kind": "generic", "playbook": playbook.SCHEDULED_RUN, "parent_task_uid": uid,
           "surface": str(row.get("surface") or ""), "origin": "cron", **_warm(row, art, run)}
    try:
        return int(errand.escalate_to_slowbrain(f"{goal}\n{run}", context=ctx) or 0)
    except Exception as e:  # noqa: BLE001 — not started: said to him by the caller, never silence
        logger.warning(f"later: the run of {uid} could not start its worker ({e!r})")
        return 0


def _warm(row: dict, art: dict, run: str) -> dict:
    """Keep-warm (a cache of the worker form): a cadence within `KEEP_WARM_S` resumes the session of the last run's
    worker, when it ended and left its provider session id — else {} and the run is a fresh worker, with no loss."""
    from nucleo.circuit import later_rows
    if (art.get("form") or {}).get("kind") == RECIPE:
        return {}
    import time
    spec = str((row.get("schedule") or {}).get("spec") or art.get("when") or "")
    gap = later_rows.cadence_s(later_rows._sch().parse_schedule(spec, now=time.time()) or {}, time.time())
    last = _f._ts().task_get(str((art.get("runs") or {}).get("worker") or "")) or {}
    if not (0 < gap <= KEEP_WARM_S and last.get("session_id") and last.get("state") in _f._ts().DONE_STATES):
        return {}
    return {"resume": {"native_sid": str(last["session_id"]), "cwd": str(last.get("cwd") or ""),
                       "rebrief": f"[SCHEDULED RUN, same session] Do it again now. {run}"}}


# ── the recipe: its one door (`choose_form`) and its fire (`run_recipe`) ──────────────────────────────────────────
def _steps_refused(steps) -> str:
    """'' when every step names a DECLARED action whose declared effects are only reads (`data.read`, `output.answer`, from
    `widgets.effects.of`: no write, no start, no mount, nothing that leaves; unreadable or none → refused), with data
    only (`STEP_KEYS`, a flat payload of plain values) — else what is wrong. No row holds code."""
    from widgets import effects, runtime
    read_only = frozenset({effects.DATA_READ, effects.OUTPUT_ANSWER})
    if not isinstance(steps, list) or not 0 < len(steps) <= MAX_STEPS:
        return f"a recipe is 1 to {MAX_STEPS} steps"
    for st in steps:
        if not isinstance(st, dict) or set(st) - set(STEP_KEYS) or not isinstance(st.get("payload", {}), dict):
            return f"a step is only {{{', '.join(STEP_KEYS)}}} with a payload object"
        if any(isinstance(v, (dict, list)) for v in (st.get("payload") or {}).values()):
            return "a step's payload holds plain values only"
        wid, act = str(st.get("widget") or ""), str(st.get("action") or "")
        if act not in ((runtime.get(wid) or {}).get("actions") or {}):
            return f"«{wid}.{act}» is not an action that widget declares"
        try:
            fx = effects.of(wid, act)
        except Exception:  # noqa: BLE001 — unreadable: in doubt, refused
            fx = frozenset()
        if not fx or not fx <= read_only:
            return f"«{wid}.{act}» does more than read ({', '.join(sorted(fx - read_only)) or 'no effect declared'})"
    return ""


async def _cook(uid: str, steps: list, template: str) -> tuple[str, str]:
    """Run each step through the worker act's WHOLE door under the row's record — its policy first (anything but an
    immediate ALLOW is refused here: a recipe never asks), then `_one_act` (exit gate, consent, taint, parking) — and
    fill the template from what they returned: `(sentence, "")`, or `("", why)` — an act refused or failed, a slot
    with no value, or a slot two steps both fill (one slot, one source)."""
    import string

    from nucleo.cli import worker_api
    rec, got, src = _f.record(uid), {}, {}
    slots = [f for _t, f, _s, _c in string.Formatter().parse(template) if f]
    for st in steps:
        call = {"widget_id": st["widget"], "action": st["action"], "payload": dict(st.get("payload") or {})}
        if worker_api.classify_act("widget_data", call, rec) != worker_api.ALLOW:
            return "", f"{st['widget']}.{st['action']} is not run without asking: a recipe never asks"
        res = await worker_api._one_act(rec, "widget_data", call)
        if not (isinstance(res, dict) and res.get("ok")) or res.get("status") or res.get("skipped"):
            return "", str((res or {}).get("error") or f"{st['widget']}.{st['action']} did not answer")[:200]
        for k, v in (res.get("result") if isinstance(res.get("result"), dict) else res).items():
            if k in slots and k in src:
                return "", f"«{k}» comes from two steps ({src[k]}, {st['widget']}.{st['action']}): one slot, one source"
            got[k], src[k] = v, f"{st['widget']}.{st['action']}"
    empty = [f for f in slots if got.get(f) in (None, "")]
    if not slots or empty:
        return "", f"no value for {', '.join(empty) or 'any slot'} (it returned {', '.join(sorted(got))[:160]})"
    return template.format(**{f: got[f] for f in slots}), ""


async def choose_form(uid: str, payload: dict) -> dict:
    """THE door that writes a `goal` row's form, called by its run's worker (`act schedule_form`). A recipe is checked
    (`_steps_refused`) and cooked ONCE now: it is written only if it fills every slot. `{ok, form, said?}` or
    `{ok: False, error}`."""
    row, art = _f._ts().task_get(uid) or {}, _f._ts().artifact_get(uid, _l.SLOT) or {}
    kind, why = str(payload.get("form") or "").strip(), str(payload.get("why") or "").strip()
    if not _l.mine(row) or art.get("does") != "goal":
        return {"ok": False, "error": "this task has no scheduled goal row to choose a form for"}
    if kind not in (RECIPE, WORKER) or not why:
        return {"ok": False, "error": f"`form` is {RECIPE} or {WORKER}, with `why` in one line"}
    form = {"kind": kind, "why": why[:200], "rev": int((art.get("form") or {}).get("rev") or 0) + 1, "fails": 0}
    said = ""
    if kind == RECIPE:
        steps, template = payload.get("steps"), str(payload.get("template") or "")
        if (bad := _steps_refused(steps)) or not template:
            return {"ok": False, "error": bad or "a recipe needs its `template`, a sentence with {slots}"}
        said, bad = await _cook(uid, steps, template)
        if bad:
            return {"ok": False, "error": f"the recipe did not fill its sentence: {bad}"}
        form.update(steps=steps, template=template[:300])
    _f._ts().artifact_put(uid, _l.SLOT, {**art, "form": form})
    _l._event("🧾 a scheduled task chose its form", f"{row.get('title') or ''} · {kind} · {why[:80]}", uid,
              form=kind, rev=form["rev"], why=why[:200], steps=form.get("steps"))
    return {"ok": True, "form": kind, **({"said": said} if said else {})}


async def run_recipe(uid: str, row: dict, art: dict, now: float) -> dict:
    """A recipe fire: no model. Its sentence through the one notice door, keyed `(row, revision, instant)`; a failed
    verdict falls back to a worker in the SAME fire with the failure in its brief, and the second failure in a row
    turns the row to `worker` until a worker chooses again."""
    from nucleo.pulse import notices
    form = dict(art.get("form") or {})
    said, bad = await _cook(uid, form.get("steps") or [], str(form.get("template") or ""))
    if not bad:
        rev = int((art.get("runs") or {}).get("rev") or 1)
        got = await notices.notify(str(row.get("title") or "zaelar"), said, kind="reminder",
                                   key=f"{_l.ORIGIN}:{uid}:{rev}:{int(now // 60)}",
                                   detail={"task_id": uid, "origin": _l.ORIGIN, "interrupts": "rule"})
        art = {**art, "form": {**form, "fails": 0}}
        return _f.rest(uid, row, art, now, ok=bool(got.get("id") or got.get("channel")), result=said, form=RECIPE,
                       energy=0.0)
    fails = int(form.get("fails") or 0) + 1
    form = {**form, "fails": fails, **({"kind": WORKER, "why": f"its recipe failed {fails} times: {bad}"[:200]}
                                       if fails >= FAILS_TO_WORKER else {})}
    art = {**art, "form": form}
    _f._ts().artifact_put(uid, _l.SLOT, art)
    return run_goal(uid, row, art, now, failed=bad, form=RECIPE)

