"""Timed work lives on numbered rows. The scheduler clock is a derived index rebuilt by later.reconcile.
A row says a fixed sentence, holds an approved act or starts a goal. Recurrences live until stopped unless
given an end. Only a matching row, payload and clock can attest to a schedule.
"""
from __future__ import annotations

import time

from nucleo.circuit import later as _l

SAY, ACT, GOAL = "say", "act", "goal"     # what a timed row does: its sentence, a held act, fresh work (F2)
DOES = (SAY, ACT, GOAL)
NO_END = 0.0


def _ts():
    return _l._ts()


def _sch():
    from nucleo.pulse import scheduler
    return scheduler


def cadence_s(sch: dict, now: float) -> float:
    """The gap between two fires of a recurring spec, measured on the spec itself (0 for one instant)."""
    if sch.get("type") == "interval":
        return float(sch.get("interval_s") or 0)
    if sch.get("type") == "cron":
        first = float(sch.get("next_run") or now)
        nxt = _sch().next_cron(str(sch.get("cron") or ""), first)
        return float(nxt - first) if nxt else 0.0
    return 0.0


def lifetime(sch: dict, now: float, until: str = "") -> tuple[float, str]:
    """`(lives_until, error)`: one instant has no life of its own — how late its fire is, and its `if_late`, decide it
    (`later_fire.fire`); a repetition lives until the end he named (`until`: an ISO local date-time or «2h», read by
    the scheduler's parser), else `NO_END` — it lives on."""
    if sch.get("type") == "once":
        return 0.0, ""
    if str(until or "").strip():
        end = _sch().parse_schedule(str(until).strip(), now=now)
        if not end or end.get("type") != "once":
            return 0.0, "bad_until"
        return float(end["next_run"]), ""
    return NO_END, ""


def _spec_of(raw: str, sch: dict) -> str:
    """What the clock is rebuilt from: one instant as its absolute stamp (a relative «30m» would move at each boot),
    a repetition as he gave it."""
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(sch["next_run"])) if sch.get("type") == "once" else raw


def clock(uid: str, spec: str, title: str):
    job = _sch().once("", spec, name=title, key=f"{_l.ORIGIN}:{uid}", origin=_l.ORIGIN)
    return job if (job or {}).get("ok") else None


def schedule(does: str, when: str, *, say: str = "", goal: str = "", until: str = "", title: str = "",
             parent: str = "", surface: str = "", now: float | None = None, if_late: str = "") -> dict:
    """Create or verify an existing timed row before the first goal can run."""
    now = time.time() if now is None else now
    what = str(say if does == "say" else goal if does == "goal" else "").strip()
    if does not in ("say", "goal") or not what:
        return {"ok": False, "error": "no_what" if does in ("say", "goal") else "bad_does"}
    sch = _sch().parse_schedule(str(when or "").strip(), now=now)
    if not sch:
        return {"ok": False, "error": "bad_time"}
    lives, bad = lifetime(sch, now, until)
    if bad:
        return {"ok": False, "error": bad}
    mode = _mode(sch)
    spec = _spec_of(str(when).strip(), sch)
    if (rings := ringing_at(int(sch["next_run"]) if mode == "scheduled" else spec, does, what, parent)) is not None:
        return _verified(rings, sch, spec, lives, does, what, if_late, existed=True)
    uid, name, num = opened(does, what, sch, spec, lives, title=title, parent=parent, surface=surface, now=now,
                            if_late=if_late)
    job = clock(uid, spec, name)
    if job is None:
        from nucleo import circuit
        circuit.settle(row=uid, state="failed", why="clock_not_written")
        return {"ok": False, "error": "clock_not_written"}
    from nucleo.circuit import waits
    waits.parked(uid, {**(_ts().task_get(uid) or {}).get("schedule", {}), "job": int(job["id"])})
    got = _verified(uid, sch, spec, lives, does, what, if_late)
    if not got["ok"]:
        from nucleo import circuit
        circuit.settle(row=uid, state="failed", why=got["error"])
        _sch().cancel(str(job["id"]), key=f"{_l.ORIGIN}:{uid}")
        return got
    _l._event("⏰ a task is scheduled", f"{name} — {sch.get('display') or spec}", uid, job=job["id"], does=does,
              mode=mode, spec=spec, num=num, next_run=int(sch["next_run"]), lives_until=int(lives) or None, parent=parent)
    if does == "goal" and mode == "recurring":    # its first run is now (F2): the clock rings the later ones
        from nucleo.circuit import later_goal
        later_goal.run_goal(uid, _ts().task_get(uid) or {}, _ts().artifact_get(uid, _l.SLOT) or {}, now, first=True)
    return got


def _matches(clock, sch):
    if not clock.get("next_run") or clock.get("type") != sch["type"]:
        return False
    if sch["type"] == "once":
        return int(clock["next_run"]) // 60 == int(sch["next_run"]) // 60
    field = "interval_s" if sch["type"] == "interval" else "cron"
    return clock.get(field) == sch[field]


def _verified(uid, sch, spec, lives, does, what, late, *, existed=False):
    row, art = _ts().task_get(uid) or {}, _ts().artifact_get(uid, _l.SLOT) or {}
    clock = _sch().pending_schedule(_l._job_of(row), f"{_l.ORIGIN}:{uid}")
    if not (_matches(clock, sch) and (sch["type"] != "once" or _l.if_late(art.get(_l.IF_LATE)) == _l.if_late(late))
            and row.get("state") in ("waiting", "running") and row.get("mode") == _mode(sch)
            and int(row.get("lives_until") or 0) == int(lives) and (row.get("schedule") or {}).get("spec") == spec
            and art.get("when") == spec and art.get("does") == does and _sch().key_for(art.get(does)) == _sch().key_for(what)):
        return {"ok": False, "error": "schedule_mismatch", "task": uid}
    return {"ok": True, "task": uid, "num": row["num"], "mode": row["mode"], "when": sch.get("display") or spec,
            "next": int(clock["next_run"]), "until": time.strftime("%Y-%m-%d %H:%M", time.localtime(lives)) if lives else "",
            **({"existed": True} if existed else {})}


def opened(does: str, what: str, sch: dict, spec: str, lives: float, *, title: str = "", parent: str = "",
           surface: str = "", now: float, runs: dict | None = None, if_late: str = "") -> tuple[str, str, int]:
    """Write a timed row with no clock yet — its `#n`, lifetime and what it does: `(uid, title, num)`. The caller gives
    it its clock (`schedule` a new one, `later_migrate` an existing one it adopts)."""
    uid, name, mode = _l.new_uid(), str(title or what)[:120], _mode(sch)
    from nucleo.circuit import waits
    waits.parked(uid, {"type": sch["type"], "display": sch.get("display") or spec, "next_run": int(sch["next_run"]),
                       "spec": spec}, now, title=name, goal=what if does == "goal" else name, due_at=int(sch["next_run"]),
                 kind="scheduled", origin=_l.ORIGIN, surface=surface, parent_id=parent, mode=mode)
    waits.parked(uid, (_ts().task_get(uid) or {}).get("schedule") or {}, lives_until=int(lives) or None, mode=mode,
                 due_at=int(sch["next_run"]))
    _ts().artifact_put(uid, _l.SLOT, {"does": does, does: what, "when": spec, "display": sch.get("display") or spec,
                                      "at": int(sch["next_run"]), "from": parent, "parked_at": now,
                                      "runs": runs or {"fire_count": 0, "rev": 1},
                                      **({_l.IF_LATE: _l.if_late(if_late)} if mode == "scheduled" else {})})
    return uid, name, _ts().numbered_at_birth(uid)


def _mode(sch: dict) -> str:
    return "scheduled" if sch.get("type") == "once" else "recurring"


def ringing_at(at, does: str, what: str, parent: str = "") -> str | None:
    """Match one-offs by minute and repeats by spec. A conflicting end must not create another clock."""
    key, once = _sch().key_for(what), isinstance(at, int)
    for r in live():
        art = _ts().artifact_get(str(r["id"]), _l.SLOT) or {}
        when = int(art.get("at") or 0) // 60 == at // 60 if once else str(art.get("when") or "") == at
        if (r.get("mode") == ("scheduled" if once else "recurring") and art.get("does") == does and when
                and str(r.get("parent_id") or "") == parent and _sch().key_for(art.get(does)) == key):
            return str(r["id"])
    return None


# ── what it says about itself: OPEN's line, the board's fields ───────────────────────────────────────────────
def mine(row: dict | None) -> bool:
    """A timed row of this door (any `does`, either mode)."""
    return bool(row) and str(row.get("origin") or "") == _l.ORIGIN and _l.is_timed(row.get("id"))


def live() -> list[dict]:
    """Every timed row still alive (waiting for its time, firing, or waiting for him), oldest first."""
    return [r for r in _ts().tasks_where(states=("waiting", "running"), modes=("scheduled", "recurring"),
                                         visible_only=False, limit=500) if mine(r)]


def next_run(row: dict) -> int | None:
    """When its clock rings next, read from the CLOCK by its job (never copied onto the row): None with no clock."""
    job = _l._job_of(row)
    j = next((j for j in _sch().list_jobs(active_only=True) if job and str(j["id"]) == job), None)
    return int(j["next_run"]) if j and isinstance(j.get("next_run"), (int, float)) else None


def facts(row: dict) -> dict:
    """What the board and OPEN show of a timed row: `#n`, what it does, its cadence, next, until, last."""
    art = _ts().artifact_get(str(row.get("id") or ""), _l.SLOT) or {}
    runs = art.get("runs") or {}
    return {"num": row.get("num"), "does": art.get("does") or ("act" if art.get("retained") else ""),
            "cadence": str(art.get("display") or (row.get("schedule") or {}).get("display") or ""),
            "next_run": next_run(row), "lives_until": row.get("lives_until"),
            "fire_count": int(runs.get("fire_count") or 0), "last_fired": runs.get("last_fired"),
            "last_result": str(runs.get("last_result") or ""), "last_ok": runs.get("last_ok"),
            "form": str((art.get("form") or {}).get("kind") or "")}


def _hm(at) -> str:
    if not at:
        return "none"
    t = time.localtime(float(at))
    return time.strftime("%H:%M" if time.strftime("%Y-%m-%d", t) == time.strftime("%Y-%m-%d") else "%Y-%m-%d %H:%M", t)


def line(row: dict) -> str:
    """One timed row as the model reads it in OPEN: `#n · scheduled · what · cadence · next · until · last`."""
    f = facts(row)
    bits = [f"#{f['num']}", "scheduled", " ".join(str(row.get("title") or "").split())[:120], f["cadence"],
            f"does {f['does']}", f"next {_hm(f['next_run'])}" if row.get("state") == "waiting" else "firing now",
            f"until {_hm(f['lives_until'])}" if row.get("mode") == "recurring" and f["lives_until"] else ""]
    if f["fire_count"]:
        last = f["last_result"][:120]
        bits.append(f"fired {f['fire_count']}× · last {_hm(f['last_fired'])}" + (f": «{last}»" if last else ""))
    if row.get("state") == "waiting" and row.get("waiting_for") != _l.TIME and row.get("ask"):
        bits.append(f"ASKED: «{str(row['ask'])[:200]}»")
    return " · ".join(b for b in bits if b)


# ── stop and change by #n: each answered by a receipt read back from the row and its clock ──────────────────
def receipt(uid: str) -> dict:
    """What IS true of the row and its clock now: its state, whether a clock still rings for it, when."""
    row = _ts().task_get(uid) or {}
    job = _l._job_of(row)
    pending = _sch().is_pending(job) if job else None
    return {"task": f"#{row.get('num')}" if row.get("num") else uid, "title": row.get("title"),
            "state": row.get("state"), "clock": "ringing" if pending else "none",
            **({"next": _hm(next_run(row)), "cadence": facts(row)["cadence"],
                **({"until": _hm(row["lives_until"])} if row.get("lives_until") else {})} if pending else {})}


def stop(uid: str, why: str = "stopped") -> dict:
    """Stop a timed row (`why`: his stop, or `said_no` to its question): the row cancelled and its clock out of the scheduler. `ok` is the reading afterwards — the row
    `cancelled` and no clock ringing for it — never the door's intention; an ended row is no stop (`not_live`)."""
    row = _ts().task_get(uid) or {}
    if not mine(row) or row.get("state") in _ts().DONE_STATES:
        return {"ok": False, "error": "not_live", **receipt(uid)}
    from nucleo import circuit
    circuit.settle(row=uid, state="cancelled", why=why)
    if (job := _l._job_of(row)) and _sch().is_pending(job):
        _sch().cancel(job, key=f"{_l.ORIGIN}:{uid}")
    got = receipt(uid)
    ok = got["state"] == "cancelled" and got["clock"] == "none"
    _l._event("⏹ a scheduled task stopped", f"{got.get('task')} · {got.get('title') or ''}", uid, ok=ok, receipt=got)
    return {"ok": ok, **got}


def change(uid: str, *, when: str = "", until: str = "", title: str = "", now: float | None = None) -> dict:
    """A timed row's cadence (`when`), end (`until`) or waiting reminder's words (`title`), on the SAME row and #n."""
    now, what = (time.time() if now is None else now), str(title or "").strip()
    row = _ts().task_get(uid) or {}
    if not mine(row) or row.get("state") in _ts().DONE_STATES:
        return {"ok": False, "error": "not_live", **receipt(uid)}
    if not str(when or "").strip() and not str(until or "").strip() and not what:
        return {"ok": False, "error": "nothing_to_change", **receipt(uid)}
    art = _ts().artifact_get(uid, _l.SLOT) or {}
    if what and (art.get("does") != SAY or row.get("state") != "waiting"):   # an act or goal keeps its work
        return {"ok": False, "error": "not_a_reminder" if art.get("does") != SAY else "in_course", **receipt(uid)}
    if art.get("retained") and str(when or "").strip():
        return {"ok": False, "error": "an act held for later keeps its instant: stop it and ask again", **receipt(uid)}
    old, key, when = _l._job_of(row), f"{_l.ORIGIN}:{uid}", str(when or "").strip()
    spec = when or str(art.get("when") or (row.get("schedule") or {}).get("spec") or "")
    sch = _sch().parse_schedule(spec, now=now)
    if not sch or not art.get("does"):
        return {"ok": False, "error": "bad_time", **receipt(uid)}
    if until and sch["type"] == "once":
        return {"ok": False, "error": "bad_until", **receipt(uid)}
    spec, mode = _spec_of(spec, sch), _mode(sch)
    lives, bad = lifetime(sch, now, until) if until or mode == "scheduled" else (row.get("lives_until") or NO_END, "")
    if bad:
        return {"ok": False, "error": bad, **receipt(uid)}
    job = clock(uid, spec, str(row.get("title") or "")) if when else {"id": old}
    jid = str((job or {}).get("id") or "")
    actual = _sch().pending_schedule(jid, key)
    if not _matches(actual, sch) or (jid != old and job.get("existed")):
        if jid and jid != old and not job.get("existed"):
            _sch().cancel(jid, key=key)
        return {"ok": False, "error": "clock_not_written", **receipt(uid)}
    at = int(actual["next_run"])
    schedule = dict(type=sch["type"], display=sch["display"], next_run=at, spec=spec, job=int(jid))
    runs = {**(art.get("runs") or {}), "rev": int((art.get("runs") or {}).get("rev") or 1) + 1}
    new = {**art, "when": spec, "display": sch["display"], "at": at, "runs": runs, **({SAY: what} if what else {})}
    from nucleo.circuit import waits
    moved = waits.parked(uid, schedule, lives_until=int(lives) or None, mode=mode, due_at=at,
                         _artifact=(_l.SLOT, art, new, row), **({"title": what[:120], "goal": what} if what else {}))
    if jid != old:
        _sch().cancel(old if moved else jid, key=key)
    got = receipt(uid)
    check = _ts().task_get(uid) or {}
    ok = bool(moved and _ts().artifact_get(uid, _l.SLOT) == new and check.get("schedule") == schedule
              and _verified(uid, sch, spec, lives, new["does"], new[new["does"]], new.get(_l.IF_LATE))["ok"])
    _l._event("✏️ a scheduled task changed", f"{got.get('task')} · {got.get('cadence') or ''}", uid, ok=ok,
              rev=runs["rev"], spec=spec, mode=mode, lives_until=int(lives) or None, receipt=got)
    return {"ok": ok, **({"rev": runs["rev"]} if ok else {"error": "schedule_mismatch"}), **got}
